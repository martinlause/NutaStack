"""Run the NutaLLM agent behind the desktop session, using its shared AI connection."""
from pydantic import SecretStr
from nutallm.config import Settings
from nutallm.llm import LLMClient, LLMError
from nutallm.main import create_app


class SharedModel:
    def __init__(self, store, transport=None):
        self.store, self.transport = store, transport

    async def stream(self, messages, tools=None):
        saved = self.store.load().ai
        if not saved.base_url or not saved.model:
            raise LLMError('Bitte zuerst die KI-Anbindung in NutaStack einrichten. / Configure the AI connection in NutaStack first.')
        try:
            key = "" if saved.provider == "ollama" else self.store.ai_secret()
        except Exception as exc:
            raise LLMError('Der API-Schlüssel konnte nicht aus dem Schlüsselbund gelesen werden.') from exc
        provider = saved.provider
        base = saved.base_url.rstrip('/')
        if base.endswith('/chat/completions'):
            base = base[:-len('/chat/completions')]
        if provider == 'anthropic' and base.endswith('/v1/messages'):
            base = base[:-len('/v1/messages')]
        if provider == 'gemini':
            base = base.removesuffix('/v1beta') + '/v1beta/openai'
        cfg = Settings(_env_file=None, _env_prefix='NUTASTACK_LLM_UNUSED_',
            llm_provider=provider if provider in ('anthropic','openai') else 'openai-compatible',
            llm_base_url=base, llm_api_key=SecretStr(key or ''), llm_model=saved.model,
            llm_verify_tls=saved.verify_tls, llm_extra_body={})
        client = LLMClient(cfg,transport=self.transport)
        try:
            async for event in client.stream(messages,tools):
                yield event
        finally:
            await client.aclose()


def create_desktop_llm(store):
    store.data_dir.mkdir(parents=True, exist_ok=True)
    settings = Settings(_env_file=None, _env_prefix='NUTASTACK_LLM_UNUSED_',
        auth_mode='forwardauth', app_prefix='', db_path=str(store.data_dir/'nutallm.sqlite3'),
        llm_base_url='http://127.0.0.1:11434/v1', llm_model='NutaStack KI-Anbindung',
        actions_enabled=True, mcp_token=SecretStr(''), prism_host='', nutavault_url='')
    app = create_app(settings=settings,llm=SharedModel(store))
    @app.middleware('http')
    async def current_model(request, call_next):
        if request.url.path.endswith('/api/me'):
            saved = store.load().ai
            settings.llm_model = saved.model or 'KI-Anbindung einrichten'
            settings.model_info = {
                'name': settings.llm_model,
                'summary': 'NutaLLM verwendet die gemeinsame KI-Anbindung von NutaStack.',
                'facts': [['Anbieter',saved.provider],['Modell',saved.model or 'Nicht eingerichtet'],
                          ['Gespräche','Lokal im NutaStack-Datenordner']],
                'strengths': ['Chat und lesende Diagnosewerkzeuge über das ausgewählte Modell'],
                'limits': ['Das Modell muss Werkzeugaufrufe unterstützen.',
                           'Bei externen Anbietern werden Nachrichten und Werkzeugergebnisse an diesen Anbieter übertragen.',
                           'Die vollständige NutaVault-Wissensbasis ist nicht enthalten.'],
                'assessment': ''}
        return await call_next(request)
    return app
