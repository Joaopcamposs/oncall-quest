"""Conversa do time: cada fala sai uma vez, quando o relógio e o sistema pedem."""

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Line:
    """Uma fala e a condição para ela sair."""

    who: str
    text: str
    # Estado que precisa estar valendo ("sempre" não espera nada).
    when: str = "sempre"
    # Segundos com o estado valendo (ou desde o início, para "sempre").
    after: float = 0.0


@dataclass(frozen=True, slots=True)
class Message:
    """Fala já publicada."""

    who: str
    text: str
    clock: str


@dataclass
class Chat:
    """Publica as falas do roteiro conforme os estados ficam verdadeiros."""

    script: list[Line]
    start_minutes: int
    messages: list[Message] = field(default_factory=list)
    since: dict[str, float] = field(default_factory=dict)
    sent: set[int] = field(default_factory=set)

    def clock(self, elapsed: float) -> str:
        """Relógio da história."""
        total = self.start_minutes + int(elapsed // 60)
        return f"{total // 60 % 24:02d}:{total % 60:02d}"

    def tick(self, now: float, elapsed: float, states: set[str]) -> None:
        """Atualiza há quanto tempo cada estado vale e publica o que ficou devido."""
        active = states | {"sempre"}
        for name in list(self.since):
            if name not in active:
                del self.since[name]
        for name in active:
            self.since.setdefault(name, now - elapsed if name == "sempre" else now)
        for index, line in enumerate(self.script):
            if index in self.sent or line.when not in self.since:
                continue
            if now - self.since[line.when] >= line.after:
                self.sent.add(index)
                self.messages.append(Message(line.who, line.text, self.clock(elapsed)))
