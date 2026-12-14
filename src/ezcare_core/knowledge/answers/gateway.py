"""One bounded Gateway call; production Groq stays behind explicit execution permission."""

from ezcare_gateway import ErrorCode, ErrorResponse, Gateway, GatewaySettings, GroqProvider


class GatewayAnswers:
    def __init__(self, settings, *, mock_provider=None, provider_factory=None):
        if isinstance(mock_provider, GroqProvider):
            raise ValueError("A live Groq adapter cannot be marked as a mock.")
        self.settings = settings
        self.mock_provider = mock_provider
        self.provider_factory = provider_factory

    async def generate(self, request, check, output_guard, remaining):
        config = self.settings
        if self.mock_provider is None and not config.live_provider_authorized:
            return ErrorResponse.from_code(request.request_id, ErrorCode.CONFIGURATION_ERROR)
        settings = GatewaySettings(
            provider=config.provider,
            model_id=config.model_id,
            allowed_model_ids=config.allowed_models,
            policy_version="0.2.2-F",
            timeout_ms=max(1, min(config.provider_timeout_ms, int(remaining * 1000))),
            max_input_tokens=config.max_input_tokens,
            max_output_tokens=config.max_output_tokens,
            max_retries=0,
            require_request_hook=True,
            require_response_hook=True,
        )

        async def input_hook(candidate):
            return candidate == request and await check()

        async def response_hook(candidate, output):
            return candidate == request and output_guard(output) and await check()

        async def invoke(provider):
            return await Gateway(
                settings, provider, request_hook=input_hook, response_hook=response_hook
            ).run(request)

        if self.mock_provider is not None:
            return await invoke(self.mock_provider)
        if self.provider_factory is None and config.provider != "groq":
            return ErrorResponse.from_code(request.request_id, ErrorCode.CONFIGURATION_ERROR)
        factory = self.provider_factory or GroqProvider.from_env
        async with factory() as provider:
            return await invoke(provider)
