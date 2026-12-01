"""Необязательный ИИ-советник на Claude API. Нужен ключ в config.json (anthropic_api_key)."""
from paths import log

SYSTEM = (
    "Ты — тренер по Dota 2. По краткому описанию матча дай 3-5 конкретных советов на русском: "
    "что собрать следующим и почему (против каких врагов), как играть ближайшие минуты, "
    "чего опасаться. Каждый совет — одна строка до 90 символов, без вступлений."
)


class AIAdvisor:
    def __init__(self, api_key: str, model: str):
        self.client = None
        self.model = model
        if api_key:
            try:
                import anthropic
                self.client = anthropic.Anthropic(api_key=api_key)
            except ImportError:
                log("[ИИ] пакет anthropic не установлен: pip install anthropic")

    @property
    def available(self) -> bool:
        return self.client is not None

    def ask(self, situation: str) -> list:
        if not self.client:
            return ["ИИ-советник выключен: укажите anthropic_api_key в config.json"]
        try:
            msg = self.client.messages.create(
                model=self.model, max_tokens=400, system=SYSTEM,
                messages=[{"role": "user", "content": situation}],
            )
            text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
            return [l.strip("-• ").strip() for l in text.splitlines() if l.strip()][:6]
        except Exception as e:
            return [f"Ошибка ИИ: {e}"]
