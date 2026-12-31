"""Mescla e validação de overlays por stack de linguagem."""

from oncall_quest.backend.domain.scenario import (
    Action,
    Artifact,
    Character,
    Criterion,
    GlossaryItem,
    Node,
    NodeOverride,
    Outcome,
    Round,
    ScenarioMeta,
    Stack,
    StackRoundOverlay,
)


class StackMerger:
    """Regras puras de mescla de metadados e rodadas com o overlay de uma stack."""

    @staticmethod
    def merge_meta(meta: ScenarioMeta, stack: Stack) -> ScenarioMeta:
        """Aplica papel do jogador, glossário, resumo e tags da stack aos metadados do cenário."""
        characters = [
            Character(id=c.id, name=c.name, role=stack.player_role) if c.id == "voce" else c
            for c in meta.characters
        ]
        glossary = [
            GlossaryItem(term=item.term, definition=stack.glossary_override[item.term])
            if item.term in stack.glossary_override
            else item
            for item in meta.glossary
        ]
        glossary.extend(stack.glossary_extra)
        return meta.model_copy(
            update={
                "summary": stack.summary if stack.summary is not None else meta.summary,
                "tags": list(stack.tags) if stack.tags is not None else list(meta.tags),
                "characters": characters,
                "glossary": glossary,
            }
        )

    @staticmethod
    def merge_round(
        round: Round, overlay: StackRoundOverlay, where: str
    ) -> tuple[Round, list[str]]:
        """Mescla uma rodada base com o overlay da stack e aponta ids inválidos."""
        errors: list[str] = []
        artifact_ids = {a.id for a in round.artifacts}
        node_map = {n.id: n for n in round.nodes}
        criterion_ids = {c.id for c in round.rubric}

        for aid in overlay.artifacts:
            if aid not in artifact_ids:
                errors.append(f"{where}: artefato inexistente no overlay '{aid}'")

        for nid, node_ov in overlay.nodes.items():
            base_node = node_map.get(nid)
            if base_node is None:
                errors.append(f"{where}: nó inexistente no overlay '{nid}'")
                continue
            if node_ov.outcome is not None and base_node.outcome is None:
                errors.append(f"{where}: nó '{nid}' não tem outcome na base")
            action_ids = {a.id for a in base_node.actions}
            for act_id in node_ov.actions:
                if act_id not in action_ids:
                    errors.append(f"{where}: ação inexistente no overlay '{act_id}' (nó '{nid}')")

        for cid in overlay.rubric:
            if cid not in criterion_ids:
                errors.append(f"{where}: critério inexistente no overlay '{cid}'")

        artifacts = [StackMerger._merge_artifact(a, overlay) for a in round.artifacts]
        nodes = [
            StackMerger._merge_node(n, overlay.nodes[n.id]) if n.id in overlay.nodes else n
            for n in round.nodes
        ]
        rubric = [StackMerger._merge_criterion(c, overlay) for c in round.rubric]
        merged = round.model_copy(
            update={
                "narrative": (
                    overlay.narrative if overlay.narrative is not None else round.narrative
                ),
                "artifacts": artifacts,
                "nodes": nodes,
                "rubric": rubric,
                "golden_paths": list(overlay.golden_paths),
            }
        )
        return merged, errors

    @staticmethod
    def _merge_artifact(artifact: Artifact, overlay: StackRoundOverlay) -> Artifact:
        """Sobrescreve título, linguagem e conteúdo do artefato quando presentes no overlay."""
        override = overlay.artifacts.get(artifact.id)
        if override is None:
            return artifact
        return artifact.model_copy(
            update={
                "title": override.title if override.title is not None else artifact.title,
                "language": (
                    override.language if override.language is not None else artifact.language
                ),
                "content": override.content if override.content is not None else artifact.content,
            }
        )

    @staticmethod
    def _merge_node(node: Node, override: NodeOverride) -> Node:
        """Sobrescreve falas, nudge, outcome e textos de ações de um nó."""
        outcome = node.outcome
        if override.outcome is not None and node.outcome is not None:
            outcome = Outcome(
                explanation=(
                    override.outcome.explanation
                    if override.outcome.explanation is not None
                    else node.outcome.explanation
                ),
                next_narrative=(
                    override.outcome.next_narrative
                    if override.outcome.next_narrative is not None
                    else node.outcome.next_narrative
                ),
            )
        actions = [StackMerger._merge_action(a, override) for a in node.actions]
        return node.model_copy(
            update={
                "messages": (
                    list(override.messages) if override.messages is not None else node.messages
                ),
                "revisit_messages": (
                    list(override.revisit_messages)
                    if override.revisit_messages is not None
                    else node.revisit_messages
                ),
                "timer_nudge": (
                    override.timer_nudge if override.timer_nudge is not None else node.timer_nudge
                ),
                "outcome": outcome,
                "actions": actions,
            }
        )

    @staticmethod
    def _merge_action(action: Action, node_override: NodeOverride) -> Action:
        """Sobrescreve apenas os textos (`label`, `say`, `prompt`) de uma ação."""
        act_ov = node_override.actions.get(action.id)
        if act_ov is None:
            return action
        return action.model_copy(
            update={
                "label": act_ov.label if act_ov.label is not None else action.label,
                "say": act_ov.say if act_ov.say is not None else action.say,
                "prompt": act_ov.prompt if act_ov.prompt is not None else action.prompt,
            }
        )

    @staticmethod
    def _merge_criterion(criterion: Criterion, overlay: StackRoundOverlay) -> Criterion:
        """Sobrescreve textos e soma `match_extra` do critério no overlay."""
        override = overlay.rubric.get(criterion.id)
        if override is None:
            return criterion
        return criterion.model_copy(
            update={
                "label": override.label if override.label is not None else criterion.label,
                "feedback_hit": (
                    override.feedback_hit
                    if override.feedback_hit is not None
                    else criterion.feedback_hit
                ),
                "feedback_miss": (
                    override.feedback_miss
                    if override.feedback_miss is not None
                    else criterion.feedback_miss
                ),
                "match_extra": (
                    list(override.match_extra) if override.match_extra else criterion.match_extra
                ),
            }
        )
