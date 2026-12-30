"""Version 1 ports. Adapters never receive a database handle or full settings."""
from dataclasses import dataclass
from typing import Protocol, Callable

class Problem(Exception):
    """A safe, user-facing error with no secrets or raw provider payloads."""

@dataclass(frozen=True)
class Binding:
    provider: str
    model: str

MODELS = {'pro': Binding('deepseek','deepseek-v4-pro'),
          'flash': Binding('deepseek','deepseek-flash')}

for v in ('4.3','4.5','4.6','4.7'):
    MODELS['grok'+v]=Binding('grok','grok-'+v)
for model in ('gpt-5.4-mini','gpt-5.4'):
    MODELS[model]=Binding('openai',model)
EFFORTS={k:(['none','low','medium','high','xhigh'] if v.provider=='openai' else
            ['none','low','high','max'] if v.provider=='deepseek' else
            ['none','low','medium'] if k=='grok4.3' else
            ['low','medium','high']+([] if k=='grok4.5' else ['xhigh'])) for k,v in MODELS.items()}

@dataclass(frozen=True)
class Reply:
    data: dict
    tokens: int
    actual: str

class ModelProvider(Protocol):
    def complete(self, model: str, system: str, payload: dict) -> Reply: ...

class SearchPort(Protocol):
    def search(self, query: str, options: dict) -> list[dict]: ...

class MailPort(Protocol):
    def deliver(self, recipient: str, subject: str, body: str, mid=None) -> None: ...

class Channel(Protocol):
    """Feishu etc. must authenticate events and deduplicate event_id upstream."""
    def verify(self, headers: dict, body: bytes) -> dict: ...
    def present(self, channel_id: str, event: dict) -> None: ...

class ToolBridge(Protocol):
    """MCP/HTTP adapters must register individual reviewed read operations."""
    def describe(self) -> list[dict]: ...
    def read(self, name: str, arguments: dict, request_id: str) -> dict: ...

class ModelRouter:
    def __init__(self, providers: dict[str, ModelProvider], bindings=None):
        self.providers = providers
        self.bindings = MODELS if bindings is None else bindings

    def call(self, slot: str, system: str, payload: dict) -> Reply:
        b = self.bindings.get(slot)
        if not b or b.provider not in self.providers:
            raise Problem('未注册的模型或供应商。')
        return self.providers[b.provider].complete(b.model, system, payload)

class Tools:
    """Explicit allow-list. No implicit discovery, no side effects."""
    def __init__(self, sources: dict[str, SearchPort]):
        self.sources = dict(sources)

    def search(self, name, query, options):
        if name not in self.sources:
            raise Problem('检索来源未启用。')
        return self.sources[name].search(query, options)

RESERVED = {'feishu': 'Channel', 'mcp': 'ToolBridge', 'a2a': 'Channel',
            'openai-compatible': 'ModelProvider', 'local-model': 'ModelProvider',
            'browser': 'ToolBridge', 'scheduler': 'task.submit'}
