## llm (Python 侧: 12 文件 / 6146 行)
Go 对应。parity 链接 163 条。

### 已声明的符号级对应: 共 163 条, 前 45
  endpoints.py::key_for  ->  internal/pipeline/stage_llm_provider_keys_test.go:105
  litellm.py::LiteLLMProvider._codex_backend  ->  internal/llm/codex.go:23
  litellm.py::LiteLLMProvider._default_api_base_for_model,  ->  internal/llm/transport.go:18
  litellm.py::LiteLLMProvider.__init__  ->  internal/llm/transport.go:39
  litellm.py::LiteLLMProvider._codex_backend  ->  internal/llm/transport.go:109
  litellm.py::rewrite_proxy_model  ->  internal/llm/transport.go:149
  litellm.py::rewrite_proxy_model  ->  internal/llm/transport.go:164
  litellm.py::_api_base_needs_bearer_auth  ->  internal/llm/transport.go:260
  litellm.py::LiteLLMProvider.complete  ->  internal/llm/transport.go:400
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/transport.go:424
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/transport.go:628
  litellm.py::LiteLLMProvider.complete  ->  internal/llm/transport.go:1039
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/transport.go:1134
  litellm.py::(file-level)  ->  internal/llm/streamtoken.go:8
  litellm.py::(file-level)  ->  internal/llm/streamtoken.go:55
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/provider.go:180
  litellm.py::_credits_from_usage  ->  internal/llm/provider.go:406
  litellm.py::LiteLLMProvider._tool_to_openai_format  ->  internal/llm/provider.go:757
  litellm.py::LiteLLMProvider.__init__  ->  internal/llm/claude_code_test.go:27
  litellm.py::LiteLLMProvider  ->  internal/llm/claude_code_test.go:52
  litellm.py::LiteLLMProvider.acomplete  ->  internal/llm/claude_code_test.go:106
  litellm.py::(file-level)  ->  internal/llm/claude_code_test.go:148
  litellm.py::LiteLLMProvider.__init__  ->  internal/llm/claude_code_test.go:167
  litellm.py::(file-level)  ->  internal/llm/claude_code_test.go:189
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/stream_openai.go:16
  litellm.py::LiteLLMProvider._codex_backend  ->  internal/llm/stream_openai.go:72
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/stream_openai.go:93
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/stream_openai.go:121
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/stream_openai.go:138
  litellm.py::_is_stream_transient_error  ->  internal/llm/stream_openai.go:173
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/stream_openai.go:193
  litellm.py::(file-level)  ->  internal/llm/stream_openai.go:224
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/stream_openai.go:234
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/stream_openai.go:246
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/stream_openai.go:402
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/stream_openai.go:421
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/stream_openai.go:553
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/stream_openai.go:563
  litellm.py::_extract_text_tool_calls  ->  internal/llm/stream_openai.go:640
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/stream_openai.go:703
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/stream_thinking_test.go:115
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/stream_thinking_test.go:245
  litellm.py::_extract_text_tool_calls  ->  internal/llm/text_tool_calls.go:17
  litellm.py::LiteLLMProvider.stream  ->  internal/llm/stream.go:55
  litellm.py::_credits_from_usage  ->  internal/llm/llm.go:71

### 无 parity 链接的符号: 共 138 个, 最值得核的前 30 个
  def supports_images_in_tool_results:64
  def supports_image_tool_results:19
  def check_anthropic_compatible:255
  def check_openai_compatible:148
  def find_model_any_provider:217
  def filter_tools_for_model:32
  def check_openrouter_model:181
  def model_supports_vision:253
  def get_models_catalogue:176
  def get_provider_models:193
  class ReasoningStartEvent:52
  class ReasoningDeltaEvent:59
  def load_model_catalog:151
  def get_default_models:187
  method mark_rate_limited:67
  class ModelCatalogError:15
  def get_default_model:201
  def get_model_pricing:234
  def check_openrouter:164
  method log_pre_api_call:633
  def get_model_limits:226
  class StreamErrorEvent:112
  method has_credentials:557
  def check_anthropic:127
  class ToolResultEvent:42
  class TextDeltaEvent:15
  class EndpointError:41
  def credential_id:75
  def check_minimax:231
  class ToolCallEvent:32
  其余: anthropic.py×3, antigravity.py×6, endpoints.py×11, key_check.py×7, key_pool.py×6, litellm.py×57, mock.py×5, model_catalog.py×8, provider.py×3, stream_events.py×2