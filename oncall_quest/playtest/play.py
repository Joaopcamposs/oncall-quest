"""Cliente de terminal do jogo: mostra ao jogador só o que a tela mostra, pela API pública.

Usa apenas a biblioteca padrão e guarda a partida no arquivo de `--state`, para o arquivo poder
ser copiado para uma pasta vazia e entregue a um jogador que não pode ver o repositório.
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

SCENARIO_ID = "natal-2026"

# JSON cru da API: o arquivo roda sozinho, fora do repositório, sem os modelos do backend.
type Json = dict[str, Any]


class PlayerClient:
    """Uma partida pela API pública, com o andamento guardado em arquivo."""

    def __init__(self, base_url: str, state_path: Path) -> None:
        """Lê o andamento salvo, se houver; nada é pedido ao servidor aqui."""
        self._base_url = base_url.rstrip("/")
        self._state_path = state_path
        self._state: Json = json.loads(state_path.read_text("utf-8")) if state_path.exists() else {}

    def start(self, stack: str) -> str:
        """Abre uma partida nova e mostra a primeira cena."""
        body = {"scenario_id": SCENARIO_ID, "stack": stack}
        created = self._request("POST", "/sessions", body)
        self._state = {"session": created["session_id"], "round": created["current_round_id"]}
        return self._enter_round()

    def look(self) -> str:
        """Repete a cena inteira da rodada atual: narrativa, conversa, telas e ações."""
        return self._enter_round()

    def open_artifact(self, artifact_id: str) -> str:
        """Abre uma tela do painel e devolve o conteúdo dela."""
        turn = self._request("GET", self._round_path("/turn"), None)
        for artifact in turn["artifacts"]:
            if artifact["id"] == artifact_id:
                self._request("POST", f"{self._session_path()}/artifacts/{artifact_id}/open", None)
                return f"=== {artifact['title']} ===\n{artifact['content']}"
        return f"Não há tela com o id {artifact_id!r}."

    def act(self, action_id: str | None, text: str | None) -> str:
        """Responde ou escolhe uma ação; sem `action_id`, usa a única resposta em texto da cena."""
        turn = self._request("GET", self._round_path("/turn"), None)
        if action_id is None:
            if turn["probe"]:
                action_id = "probe"
            else:
                replies = [a["id"] for a in turn["actions"] if a["kind"] == "reply"]
                if len(replies) != 1:
                    return "Não há resposta em texto agora. Use `choose <id>`."
                action_id = replies[0]
        seen = len(turn["transcript"])
        body = {"action_id": action_id, "text": text}
        after = self._request("POST", self._round_path("/turns"), body)
        scene = self._transcript(after["transcript"][seen:])
        if after["result"] is None:
            return f"{scene}\n{self._actions(after)}"
        result = after["result"]
        self._state["round"] = result["next_round_id"]
        self._save()
        ending = "Use `next` para a próxima rodada." if result["next_round_id"] else "FIM DE JOGO."
        return f"{scene}\n{self._result(result)}\n{ending}"

    def _enter_round(self) -> str:
        """Monta a cena completa da rodada atual."""
        self._save()
        if self._state.get("round") is None:
            return "A partida acabou."
        round_ = self._request("GET", self._round_path(""), None)
        turn = self._request("GET", self._round_path("/turn"), None)
        panel = "\n".join(f"  {a['id']}: {a['title']}" for a in turn["artifacts"])
        return (
            f"##### Rodada {round_['order']}: {round_['title']} ({turn['clock']}) #####\n"
            f"{round_['narrative']}\n--- Telas (open <id>)\n{panel}\n--- Call\n"
            f"{self._transcript(turn['transcript'])}\n{self._actions(turn)}"
        )

    @staticmethod
    def _transcript(entries: list[Json]) -> str:
        """Conversa da call, uma fala por linha."""
        return "\n".join(f"[{e['from']}] {e['text']}" for e in entries)

    @staticmethod
    def _actions(turn: Json) -> str:
        """O que o jogador pode fazer agora, como aparece na tela."""
        if turn["probe"]:
            return f"--- Pergunta: {turn['probe']['question']}\n  say '<resposta>'"
        lines = []
        for action in turn["actions"]:
            if action["kind"] == "reply":
                lines.append(f"  say '<resposta>'   ({action['prompt'] or action['label']})")
            else:
                lines.append(f"  choose {action['id']}   ({action['label']})")
        return "--- O que você faz?\n" + "\n".join(lines)

    @staticmethod
    def _result(result: Json) -> str:
        """Nota, critérios e explicação, como na tela de resultado."""
        rows = [
            f"  {'x' if c['hit'] else ' '} {c['label']} ({c['earned']}/{c['points']}): "
            f"{c['feedback']}"
            for c in result["criteria"]
            if c["kind"] != "penalty" or c["hit"]
        ]
        head = f"=== RESULTADO: {result['score']}/{result['max']} nota {result['grade']} ==="
        return "\n".join(
            [head, *rows, str(result["explanation"]), str(result["next_narrative"] or "")]
        )

    def _session_path(self) -> str:
        """Caminho da partida atual na API."""
        return f"/sessions/{self._state['session']}"

    def _round_path(self, suffix: str) -> str:
        """Caminho da rodada atual na API."""
        return f"{self._session_path()}/rounds/{self._state['round']}{suffix}"

    def _save(self) -> None:
        """Guarda o andamento no arquivo de estado."""
        self._state_path.write_text(json.dumps(self._state), "utf-8")

    def _request(self, method: str, path: str, body: Json | None) -> Json:
        """Chama a API em JSON; erro HTTP encerra o comando com a mensagem do servidor."""
        request = urllib.request.Request(
            f"{self._base_url}{path}",
            data=json.dumps(body).encode() if body is not None else None,
            headers={"content-type": "application/json"},
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                raw = response.read()
        except urllib.error.HTTPError as error:
            raise SystemExit(f"Erro {error.code}: {error.read().decode()}") from None
        return json.loads(raw) if raw else {}


class CommandLine:
    """Traduz os argumentos do terminal em chamadas do `PlayerClient`."""

    @staticmethod
    def run(argv: list[str]) -> str:
        """Executa um comando e devolve o texto a mostrar."""
        parser = argparse.ArgumentParser(description="Joga o OnCall Quest pelo terminal.")
        parser.add_argument("--url", default="http://127.0.0.1:8000/quest/api")
        parser.add_argument("--state", type=Path, default=Path("partida.json"))
        commands = parser.add_subparsers(dest="command", required=True)
        commands.add_parser("start", help="abre uma partida").add_argument(
            "--stack", default="python"
        )
        commands.add_parser("look", help="mostra a cena inteira de novo")
        commands.add_parser("next", help="entra na próxima rodada")
        commands.add_parser("open", help="abre uma tela").add_argument("artifact_id")
        commands.add_parser("say", help="responde em texto").add_argument("text")
        commands.add_parser("choose", help="escolhe uma ação").add_argument("action_id")
        args = parser.parse_args(argv)
        client = PlayerClient(args.url, args.state)
        match args.command:
            case "start":
                return client.start(args.stack)
            case "open":
                return client.open_artifact(args.artifact_id)
            case "say":
                return client.act(None, args.text)
            case "choose":
                return client.act(args.action_id, None)
            case _:
                return client.look()


if __name__ == "__main__":
    sys.stdout.write(CommandLine.run(sys.argv[1:]) + "\n")
