"""Regras puras de navegação e validação de rodadas em grafo (sem banco e sem HTTP)."""

import re
from collections import deque

from oncall.domain.scenario import Action, ActionKind, Node, Round, Route, TermAlias
from oncall.services.scorer import TextMatcher

MIN_TIMER_SECONDS = 30
MAX_TIMER_SECONDS = 600


class DurationParser:
    """Extrai duração em segundos a partir de pedidos de tempo em texto livre."""

    _WORDS: dict[str, float] = {
        "um": 1.0,
        "uma": 1.0,
        "dois": 2.0,
        "duas": 2.0,
        "tres": 3.0,
        "quatro": 4.0,
        "cinco": 5.0,
        "dez": 10.0,
        "quinze": 15.0,
        "vinte": 20.0,
        "trinta": 30.0,
        "meio": 0.5,
        "meia": 0.5,
    }
    _UNITS: dict[str, int] = {
        "s": 1,
        "seg": 1,
        "segundo": 1,
        "segundos": 1,
        "min": 60,
        "minuto": 60,
        "minutos": 60,
        "minutinho": 60,
        "minutinhos": 60,
        "h": 3600,
        "hora": 3600,
        "horas": 3600,
    }
    _PATTERN = re.compile(
        r"\b(?:(?P<digits>\d+)\s*|(?P<word>um|uma|dois|duas|tres|quatro|cinco|dez|quinze|vinte|trinta|meio|meia)\s+)"
        r"(?P<unit>segundos?|seg|s|minutinhos?|minutos?|min|horas?|h)\b"
    )

    @staticmethod
    def seconds_in(text: str) -> int | None:
        """Lê a primeira duração do texto normalizado e limita entre 30 e 600 segundos."""
        normalized = TextMatcher.normalize(text)
        match = DurationParser._PATTERN.search(normalized)
        if match is None:
            return None
        digits = match.group("digits")
        amount = float(digits) if digits is not None else DurationParser._WORDS[match.group("word")]
        multiplier = DurationParser._UNITS[match.group("unit")]
        seconds = round(amount * multiplier)
        return max(MIN_TIMER_SECONDS, min(MAX_TIMER_SECONDS, seconds))


class GraphNavigator:
    """Navegação pura sobre um nó e suas ações/rotas no grafo."""

    @staticmethod
    def available_actions(node: Node, opened: set[str], visited: set[str]) -> list[Action]:
        """Devolve as ações do nó cujas condições de artefatos abertos e nós visitados valem."""
        return [
            action
            for action in node.actions
            if set(action.requires_opened) <= opened and set(action.requires_visited) <= visited
        ]

    @staticmethod
    def _route_matches(
        route: Route, normalized_text: str, opened: set[str], visited: set[str]
    ) -> bool:
        """Confere se uma rota de `reply` atende todas as condições configuradas."""
        if not (set(route.opened) <= opened and set(route.visited) <= visited):
            return False
        if route.match:
            return TextMatcher.match_groups(route.match, normalized_text)
        return True

    @staticmethod
    def regex_route(
        node: Node,
        action: Action,
        text: str | None,
        opened: set[str],
        visited: set[str],
        terms: list[TermAlias] | None = None,
    ) -> Route | None:
        """Primeira rota não padrão casada por regex/condições, ou None se só a padrão casaria."""
        if action.kind != ActionKind.REPLY or not action.routes:
            return None
        normalized = TextMatcher.canonicalize(TextMatcher.normalize(text or ""), terms or [])
        for route in action.routes[:-1]:
            if GraphNavigator._route_matches(route, normalized, opened, visited):
                return route
        return None

    @staticmethod
    def eligible_routes(action: Action, opened: set[str], visited: set[str]) -> list[Route]:
        """Rotas não padrão cujas condições `opened`/`visited` passam no estado atual."""
        if action.kind != ActionKind.REPLY or not action.routes:
            return []
        return [
            route
            for route in action.routes[:-1]
            if set(route.opened) <= opened and set(route.visited) <= visited
        ]

    @staticmethod
    def next_node_id(
        node: Node,
        action: Action,
        text: str | None,
        opened: set[str],
        visited: set[str],
        terms: list[TermAlias] | None = None,
    ) -> str:
        """Calcula o nó de destino após executar a ação no nó atual."""
        if action.kind == ActionKind.INVESTIGATE:
            return action.goto if action.goto is not None else node.id
        if action.kind == ActionKind.CHOICE:
            if action.goto is None:
                raise ValueError(f"Ação choice '{action.id}' sem goto.")
            return action.goto
        normalized = TextMatcher.canonicalize(TextMatcher.normalize(text or ""), terms or [])
        for route in action.routes:
            if GraphNavigator._route_matches(route, normalized, opened, visited):
                return route.goto
        raise ValueError(f"Ação reply '{action.id}' sem rota padrão.")


class GraphValidator:
    """Validação estrutural, de alcance e de `golden_paths` para rodadas em grafo."""

    @staticmethod
    def validate(round: Round, terms: list[TermAlias] | None = None) -> list[str]:
        """Valida a estrutura, referências, alcance, finais e `golden_paths` de uma rodada."""
        errors: list[str] = []
        artifact_ids = {a.id for a in round.artifacts}
        criterion_ids = {c.id for c in round.rubric}

        node_map: dict[str, Node] = {}
        for node in round.nodes:
            if node.id in node_map:
                errors.append(f"nó duplicado '{node.id}'")
            else:
                node_map[node.id] = node

        seen_actions: set[str] = set()
        for node in round.nodes:
            for action in node.actions:
                if action.id in seen_actions:
                    errors.append(f"ação duplicada '{action.id}'")
                seen_actions.add(action.id)

        node_ids = set(node_map)
        if not round.start or round.start not in node_ids:
            errors.append(f"start inexistente '{round.start}'")

        all_revealed: set[str] = set()
        for node in round.nodes:
            for art in node.reveal:
                if art not in artifact_ids:
                    errors.append(f"nó '{node.id}' revela artefato inexistente '{art}'")
            all_revealed.update(node.reveal)

            if node.timer_seconds is not None:
                if not (MIN_TIMER_SECONDS <= node.timer_seconds <= MAX_TIMER_SECONDS):
                    errors.append(
                        f"nó '{node.id}' tem timer_seconds={node.timer_seconds} fora do "
                        f"intervalo {MIN_TIMER_SECONDS}..{MAX_TIMER_SECONDS}"
                    )
                if not node.timer_nudge or not node.timer_nudge.strip():
                    errors.append(f"nó '{node.id}' com timer_seconds precisa de timer_nudge")

            if node.ending is not None:
                if node.actions:
                    errors.append(f"nó final '{node.id}' com ending não pode ter ações")
                if node.outcome is None:
                    errors.append(f"nó final '{node.id}' com ending precisa de outcome")
            elif not any(not a.requires_opened and not a.requires_visited for a in node.actions):
                errors.append(
                    f"nó '{node.id}' precisa de ao menos uma ação incondicional "
                    "(sem requires_opened nem requires_visited)"
                )

            for action in node.actions:
                errors.extend(GraphValidator._validate_action(action, node_ids, artifact_ids))
                all_revealed.update(action.reveal)

        for artifact in round.artifacts:
            if artifact.id not in all_revealed:
                errors.append(f"artefato '{artifact.id}' nunca é revelado no grafo")

        errors.extend(GraphValidator._validate_reachability(round, node_map))
        errors.extend(
            GraphValidator._validate_golden_paths(
                round, node_map, artifact_ids, criterion_ids, terms
            )
        )
        return errors

    @staticmethod
    def _outgoing_targets(node: Node) -> list[str]:
        """Todos os alvos declarados nas ações e rotas de um nó."""
        targets: list[str] = []
        for action in node.actions:
            if action.kind == ActionKind.INVESTIGATE:
                targets.append(action.goto if action.goto is not None else node.id)
            elif action.kind == ActionKind.CHOICE:
                if action.goto is not None:
                    targets.append(action.goto)
            else:
                targets.extend(route.goto for route in action.routes)
        return targets

    @staticmethod
    def _bfs_depths(start: str, adjacency: dict[str, set[str]]) -> dict[str, int]:
        """Calcula a menor profundidade BFS de cada nó alcançável a partir de `start`."""
        depths: dict[str, int] = {start: 0}
        queue: deque[str] = deque([start])
        while queue:
            current = queue.popleft()
            for nxt in adjacency.get(current, ()):
                if nxt not in depths:
                    depths[nxt] = depths[current] + 1
                    queue.append(nxt)
        return depths

    @staticmethod
    def _validate_action(action: Action, node_ids: set[str], artifact_ids: set[str]) -> list[str]:
        """Confere referências, rotas e campos obrigatórios de uma ação."""
        errors: list[str] = []
        for art in action.reveal:
            if art not in artifact_ids:
                errors.append(f"ação '{action.id}' revela artefato inexistente '{art}'")
        for art in action.requires_opened:
            if art not in artifact_ids:
                errors.append(f"ação '{action.id}' exige artefato inexistente '{art}'")
        for nid in action.requires_visited:
            if nid not in node_ids:
                errors.append(f"ação '{action.id}' exige nó inexistente '{nid}'")

        if action.kind == ActionKind.INVESTIGATE:
            if action.goto is not None and action.goto not in node_ids:
                errors.append(f"ação '{action.id}' aponta para goto inexistente '{action.goto}'")
        elif action.kind == ActionKind.CHOICE:
            if action.goto is None:
                errors.append(f"ação choice '{action.id}' sem goto")
            elif action.goto not in node_ids:
                errors.append(f"ação '{action.id}' aponta para goto inexistente '{action.goto}'")
        else:
            if not action.routes:
                errors.append(f"ação reply '{action.id}' sem rotas")
            else:
                for route in action.routes:
                    if route.goto not in node_ids:
                        errors.append(
                            f"rota da ação '{action.id}' aponta para goto inexistente "
                            f"'{route.goto}'"
                        )
                    for art in route.opened:
                        if art not in artifact_ids:
                            errors.append(
                                f"rota da ação '{action.id}' exige artefato inexistente '{art}'"
                            )
                    for nid in route.visited:
                        if nid not in node_ids:
                            errors.append(
                                f"rota da ação '{action.id}' exige nó inexistente '{nid}'"
                            )
                    errors.extend(
                        TextMatcher.validate_match_groups(
                            route.match, f"rota da ação '{action.id}'"
                        )
                    )
                last = action.routes[-1]
                if last.match or last.opened or last.visited:
                    errors.append(
                        f"ação reply '{action.id}' deve terminar com uma rota padrão sem condição"
                    )
        return errors

    @staticmethod
    def _validate_reachability(round: Round, node_map: dict[str, Node]) -> list[str]:
        """Confere alcance a partir de `start` e existência de caminho até um `ending`."""
        errors: list[str] = []
        forward: dict[str, set[str]] = {nid: set() for nid in node_map}
        reverse: dict[str, set[str]] = {nid: set() for nid in node_map}
        for node in round.nodes:
            for target in GraphValidator._outgoing_targets(node):
                if target in node_map:
                    forward[node.id].add(target)
                    reverse[target].add(node.id)

        if round.start and round.start in node_map:
            depths = GraphValidator._bfs_depths(round.start, forward)
            for node in round.nodes:
                if node.id not in depths:
                    errors.append(f"nó '{node.id}' inalcançável a partir de start")
                    continue
                for action in node.actions:
                    if action.kind != ActionKind.REPLY:
                        continue
                    for route in action.routes:
                        if (
                            not route.match
                            and not route.opened
                            and not route.visited
                            and route.goto in depths
                            and depths[route.goto] < depths[node.id]
                        ):
                            errors.append(
                                f"rota padrão da ação '{action.id}' no nó '{node.id}' "
                                f"volta para nó mais raso '{route.goto}'"
                            )

        endings = [node.id for node in round.nodes if node.ending is not None]
        can_finish: set[str] = set(endings)
        queue: deque[str] = deque(endings)
        while queue:
            current = queue.popleft()
            for prev in reverse.get(current, ()):
                if prev not in can_finish:
                    can_finish.add(prev)
                    queue.append(prev)
        for node in round.nodes:
            if node.id not in can_finish:
                errors.append(f"nó '{node.id}' sem caminho até um fim (ending)")
        return errors

    @staticmethod
    def _validate_golden_paths(
        round: Round,
        node_map: dict[str, Node],
        artifact_ids: set[str],
        criterion_ids: set[str],
        terms: list[TermAlias] | None = None,
    ) -> list[str]:
        """Simula cada `golden_path` do início ao fim para garantir validade no grafo."""
        errors: list[str] = []
        for golden in round.golden_paths:
            for criterion_id in golden.expected_hits + golden.expected_misses:
                if criterion_id not in criterion_ids:
                    errors.append(
                        f"golden_path '{golden.label}' cita critério inexistente '{criterion_id}'"
                    )
            if not round.start or round.start not in node_map:
                continue

            current_id = round.start
            visited: set[str] = {current_id}
            opened: set[str] = set()
            revealed: set[str] = set(node_map[current_id].reveal)
            aborted = False

            for turn in golden.turns:
                for art in turn.open:
                    if art not in artifact_ids:
                        errors.append(
                            f"golden_path '{golden.label}' abre artefato inexistente '{art}'"
                        )
                        aborted = True
                        break
                    if art not in revealed:
                        errors.append(
                            f"golden_path '{golden.label}' abre artefato não revelado '{art}'"
                        )
                        aborted = True
                        break
                    opened.add(art)
                if aborted:
                    break

                node = node_map[current_id]
                avail = {a.id: a for a in GraphNavigator.available_actions(node, opened, visited)}
                action = avail.get(turn.action)
                if action is None:
                    errors.append(
                        f"golden_path '{golden.label}' usa ação indisponível '{turn.action}' "
                        f"no nó '{current_id}'"
                    )
                    aborted = True
                    break
                if action.kind == ActionKind.REPLY:
                    if turn.text is None:
                        errors.append(
                            f"golden_path '{golden.label}' exige text na ação reply '{turn.action}'"
                        )
                        aborted = True
                        break
                    if len(turn.text) > action.max_chars:
                        errors.append(
                            f"golden_path '{golden.label}' excede max_chars em '{turn.action}'"
                        )
                        aborted = True
                        break
                try:
                    target_id = GraphNavigator.next_node_id(
                        node, action, turn.text, opened, visited, terms
                    )
                except ValueError as exc:
                    errors.append(f"golden_path '{golden.label}': {exc}")
                    aborted = True
                    break
                if target_id not in node_map:
                    aborted = True
                    break

                revealed.update(action.reveal)
                current_id = target_id
                visited.add(current_id)
                revealed.update(node_map[current_id].reveal)

            if not aborted and node_map[current_id].ending != golden.expected_ending:
                errors.append(
                    f"golden_path '{golden.label}' terminou em '{current_id}' "
                    f"(ending={node_map[current_id].ending}), esperado '{golden.expected_ending}'"
                )
        return errors
