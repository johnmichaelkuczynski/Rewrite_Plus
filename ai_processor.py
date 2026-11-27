import os
import time
import logging
import anthropic
from anthropic import Anthropic
from openai import OpenAI

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

# ── Provider configuration ─────────────────────────────────────────────────
PROVIDERS = {
    'anthropic': {
        'label': 'Anthropic (Claude)',
        'key_env': 'ANTHROPIC_API_KEY',
        'model': 'claude-3-5-sonnet-20241022',
    },
    'openai': {
        'label': 'OpenAI (GPT-4o)',
        'key_env': 'OPENAI_API_KEY',
        'model': 'gpt-4o',
    },
    'deepseek': {
        'label': 'DeepSeek',
        'key_env': 'DEEPSEEK_API_KEY',
        'model': 'deepseek-chat',
        'base_url': 'https://api.deepseek.com',
    },
    'grok': {
        'label': 'Grok (xAI)',
        'key_env': 'XAI_API_KEY',
        'model': 'grok-3-latest',
        'base_url': 'https://api.x.ai/v1',
    },
    'venice': {
        'label': 'Venice AI',
        'key_env': 'VENICE_API_KEY',
        'model': 'llama-3.3-70b',
        'base_url': 'https://api.venice.ai/api/v1',
    },
}

DEFAULT_PROVIDER = 'anthropic'

# Fallback order when the chosen provider fails
FALLBACK_ORDER = ['anthropic', 'openai', 'deepseek', 'grok', 'venice']


def _get_available_providers():
    """Return list of provider ids that have a key configured."""
    available = []
    for pid, cfg in PROVIDERS.items():
        if os.environ.get(cfg['key_env']):
            available.append(pid)
    return available


def _call_provider(provider_id, system_prompt, user_prompt, max_tokens=4000, temperature=None):
    """
    Call a single provider and return the response text.
    Raises an exception on any failure so the caller can try the next provider.
    """
    cfg = PROVIDERS[provider_id]
    api_key = os.environ.get(cfg['key_env'])
    if not api_key:
        raise ValueError(f"No API key for provider '{provider_id}'")

    logger.debug(f"Calling provider: {provider_id} ({cfg['model']})")

    if provider_id == 'anthropic':
        client = Anthropic(api_key=api_key)
        kwargs = dict(
            model=cfg['model'],
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": user_prompt}],
        )
        if system_prompt:
            kwargs['system'] = system_prompt
        if temperature is not None:
            kwargs['temperature'] = temperature
        response = client.messages.create(**kwargs)
        return response.content[0].text

    else:
        # All other providers use the OpenAI-compatible interface
        client_kwargs = {"api_key": api_key}
        if 'base_url' in cfg:
            client_kwargs['base_url'] = cfg['base_url']
        client = OpenAI(**client_kwargs)

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_prompt})

        kwargs = dict(
            model=cfg['model'],
            messages=messages,
            max_tokens=max_tokens,
        )
        if temperature is not None:
            kwargs['temperature'] = temperature
        response = client.chat.completions.create(**kwargs)
        return response.choices[0].message.content


def _stream_provider(provider_id, system_prompt, user_prompt, max_tokens=4000, temperature=None):
    """
    Stream text pieces from a single provider (generator).
    Raises an exception on failure before/while streaming.
    """
    cfg = PROVIDERS[provider_id]
    api_key = os.environ.get(cfg['key_env'])
    if not api_key:
        raise ValueError(f"No API key for provider '{provider_id}'")

    logger.debug(f"Streaming from provider: {provider_id} ({cfg['model']})")

    if provider_id == 'anthropic':
        client = Anthropic(api_key=api_key)
        kwargs = dict(
            model=cfg['model'],
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": user_prompt}],
        )
        if system_prompt:
            kwargs['system'] = system_prompt
        if temperature is not None:
            kwargs['temperature'] = temperature
        with client.messages.stream(**kwargs) as stream:
            for piece in stream.text_stream:
                yield piece
    else:
        client_kwargs = {"api_key": api_key}
        if 'base_url' in cfg:
            client_kwargs['base_url'] = cfg['base_url']
        client = OpenAI(**client_kwargs)

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_prompt})

        kwargs = dict(
            model=cfg['model'],
            messages=messages,
            max_tokens=max_tokens,
            stream=True,
        )
        if temperature is not None:
            kwargs['temperature'] = temperature
        for chunk in client.chat.completions.create(**kwargs):
            if chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content


def _stream_with_fallback(system_prompt, user_prompt, preferred_provider=None,
                          max_tokens=4000, temperature=None):
    """
    Generator: try preferred provider first, falling back to others if a
    provider fails before producing any output. If a provider fails mid-stream,
    surface an error notice (we can't un-send partial text).
    """
    preferred = preferred_provider or DEFAULT_PROVIDER
    available = _get_available_providers()
    order = [preferred] + [p for p in FALLBACK_ORDER if p != preferred]
    order = [p for p in order if p in available]

    if not order:
        yield "Error: No LLM API keys are configured. Please add at least one API key."
        return

    last_error = None
    for provider_id in order:
        produced = False
        try:
            for piece in _stream_provider(provider_id, system_prompt, user_prompt,
                                          max_tokens=max_tokens, temperature=temperature):
                produced = True
                yield piece
            if provider_id != preferred:
                logger.info(f"Fell back to provider '{provider_id}' after '{preferred}' failed.")
            return
        except Exception as e:
            last_error = e
            logger.warning(f"Provider '{provider_id}' failed during streaming: {e}")
            if produced:
                yield f"\n\n[Error: the AI provider was interrupted mid-response: {e}]"
                return

    yield f"Error: All providers failed. Last error: {last_error}"


def _call_with_fallback(system_prompt, user_prompt, preferred_provider=None,
                         max_tokens=4000, temperature=None):
    """
    Try preferred_provider first, then fall back through FALLBACK_ORDER.
    Returns (response_text, provider_used).
    """
    preferred = preferred_provider or DEFAULT_PROVIDER
    available = _get_available_providers()

    # Build the order to try: preferred first, then the rest
    order = [preferred] + [p for p in FALLBACK_ORDER if p != preferred]
    # Only try providers that have keys
    order = [p for p in order if p in available]

    if not order:
        return "Error: No LLM API keys are configured. Please add at least one API key.", None

    last_error = None
    for provider_id in order:
        try:
            text = _call_provider(provider_id, system_prompt, user_prompt,
                                   max_tokens=max_tokens, temperature=temperature)
            if provider_id != preferred:
                logger.info(f"Fell back to provider '{provider_id}' after '{preferred}' failed.")
            return text, provider_id
        except Exception as e:
            last_error = e
            logger.warning(f"Provider '{provider_id}' failed: {e}")

    return f"Error: All providers failed. Last error: {last_error}", None


# ── Public API ──────────────────────────────────────────────────────────────

def process_text(text, action, sophistication=None, length=None,
                 maintain_length=False, author_style='', custom_parameters='',
                 provider=None):
    """Process text using the specified provider with automatic fallback."""
    if not sophistication and not author_style:
        sophistication = "a high school graduate"

    try:
        if action == 'summarize':
            return _do_process(text, action, sophistication, length,
                               maintain_length, author_style, custom_parameters, provider)
        else:
            chunks = split_text(text)
            if len(chunks) == 1:
                return _do_process(chunks[0], action, sophistication, length,
                                   maintain_length, author_style, custom_parameters, provider)
            results = [
                _do_process(chunk, action, sophistication, length,
                            maintain_length, author_style, custom_parameters, provider)
                for chunk in chunks
            ]
            return '\n\n'.join(results)
    except Exception as e:
        logger.error(f"Error in process_text: {e}")
        return f"Error processing text: {e}"


def process_text_stream(text, action, sophistication=None, length=None,
                        maintain_length=False, author_style='', custom_parameters='',
                        provider=None):
    """Generator version of process_text: yields text pieces as they arrive."""
    if not sophistication and not author_style:
        sophistication = "a high school graduate"

    try:
        if action == 'summarize':
            chunks = [text]
        else:
            chunks = split_text(text)

        first = True
        for chunk in chunks:
            if not first:
                yield '\n\n'
            first = False
            system_prompt, user_prompt, temperature = _build_prompts(
                chunk, action, sophistication, length, maintain_length,
                author_style, custom_parameters)
            for piece in _stream_with_fallback(system_prompt, user_prompt,
                                               preferred_provider=provider,
                                               temperature=temperature):
                yield piece
    except Exception as e:
        logger.error(f"Error in process_text_stream: {e}")
        yield f"Error processing text: {e}"


PLAIN_TEXT_RULE = (
    "Output plain text only. Do not use Markdown or any formatting symbols: no asterisks, "
    "no pound-sign headings, no bold or italic markers, no code fences. Mark headings and "
    "section breaks simply by putting the heading on its own line with blank lines around it."
)


def _build_prompts(chunk, action, sophistication, length, maintain_length,
                   author_style, custom_parameters=''):
    """Return (system_prompt, user_prompt, temperature) for a chunk."""
    system_prompt, user_prompt, temperature = _build_prompts_base(
        chunk, action, sophistication, length, maintain_length,
        author_style, custom_parameters)
    system_prompt = f"{system_prompt}\n\n{PLAIN_TEXT_RULE}" if system_prompt else PLAIN_TEXT_RULE
    return system_prompt, user_prompt, temperature


def _build_prompts_base(chunk, action, sophistication, length, maintain_length,
                        author_style, custom_parameters=''):
    if maintain_length:
        word_count = len(chunk.split())
        length = f"approximately {word_count} words"

    length_instruction = f" The output should be {length}." if length else ""

    if action == 'homework':
        requirements = [f"Write for {sophistication}."]
        if length:
            requirements.append(f"Make the answer {length}.")
        if author_style:
            requirements.append(
                f"Use the recognizable writing style of {author_style}, while presenting "
                f"the answer as original work and never claiming {author_style} wrote it."
            )
        if custom_parameters:
            requirements.append(f"Follow these additional instructions: {custom_parameters}")

        system_prompt = (
            "You are a rigorous, perceptive homework assistant. Answer the user's question "
            "or assignment directly and completely; do not merely rewrite or paraphrase the "
            "assignment. Give a clear, original explanation with sound reasoning and relevant "
            "examples. Distinguish facts from interpretation. If the question depends on "
            "uncertain or time-sensitive facts, acknowledge uncertainty rather than inventing "
            "details. Follow every response requirement supplied by the user."
        )
        user_prompt = (
            f"Question or assignment:\n{chunk}\n\n"
            f"Response requirements:\n- " + "\n- ".join(requirements)
        )
        return system_prompt, user_prompt, 0.3

    if author_style:
        system_prompt = (
            f"You are an expert in {author_style}'s writing style with comprehensive "
            f"knowledge of their work. Your task is to rewrite text to perfectly match "
            f"their authentic voice."
        )
        user_prompt = (
            f"Rewrite this text to perfectly match {author_style}'s writing style. "
            f"Your rewrite should be so accurate that it would be indistinguishable "
            f"from {author_style}'s actual writing.\n\n"
            f"Before rewriting, deeply analyze:\n"
            f"1. {author_style}'s exact vocabulary choices and linguistic patterns\n"
            f"2. Their unique sentence structures and rhythms\n"
            f"3. Their philosophical viewpoint and way of thinking\n"
            f"4. Their signature rhetorical devices and argumentative style\n"
            f"5. Their characteristic tone and mannerisms\n\n"
            f"{_custom_instruction_block(custom_parameters)}"
            f"Text to rewrite:\n{chunk}"
        )
        return system_prompt, user_prompt, 0.2

    if custom_parameters:
        tasks = {
            'rewrite': 'Rewrite the following text',
            'summarize': 'Summarize the following text',
            'expand': 'Expand and explain the following text in detail',
        }
        task = tasks.get(action, tasks['rewrite'])
        return None, (
            f"{task} for {sophistication}.{length_instruction}\n\n"
            f"{_custom_instruction_block(custom_parameters)}"
            f"Text:\n{chunk}"
        ), None

    prompts = {
        'rewrite':  f"Rewrite the following text for {sophistication}{length_instruction}:\n\n{chunk}",
        'summarize': f"Summarize the following text for {sophistication}{length_instruction}:\n\n{chunk}",
        'expand':   f"Expand and explain the following text in detail for {sophistication}{length_instruction}:\n\n{chunk}",
    }
    return None, prompts.get(action, prompts['rewrite']), None


def _custom_instruction_block(custom_parameters):
    if not custom_parameters:
        return ""
    return (
        "Follow these custom instructions exactly. If they conflict with the length "
        f"requirement above, the custom instructions take precedence:\n{custom_parameters}\n\n"
    )


def _do_process(chunk, action, sophistication, length, maintain_length,
                author_style, custom_parameters, provider):
    system_prompt, user_prompt, temperature = _build_prompts(
        chunk, action, sophistication, length, maintain_length,
        author_style, custom_parameters)
    result, _ = _call_with_fallback(system_prompt, user_prompt,
                                     preferred_provider=provider,
                                     temperature=temperature)
    return result


def chat_with_ai(message, context, provider=None):
    """Chat with AI using the specified provider with automatic fallback."""
    try:
        max_context = 1000
        if context and len(context) > max_context:
            context = context[:max_context] + "... (truncated for length)"

        user_prompt = f"Context: {context}\n\nQuestion: {message}" if context else message
        result, _ = _call_with_fallback(None, user_prompt,
                                         preferred_provider=provider,
                                         max_tokens=1000)
        return result
    except Exception as e:
        logger.error(f"Error in chat_with_ai: {e}")
        return f"Error in chat: {e}"


def get_available_providers():
    """Return list of (id, label) for providers that have API keys."""
    available = _get_available_providers()
    return [(pid, PROVIDERS[pid]['label']) for pid in FALLBACK_ORDER if pid in available]


def split_text(text, max_chunk_size=4000):
    """Split text into chunks while preserving paragraph structure."""
    if len(text) <= max_chunk_size:
        return [text]

    paragraphs = text.split('\n\n')
    chunks = []
    current_chunk = []
    current_size = 0

    for paragraph in paragraphs:
        paragraph_size = len(paragraph)
        if current_size + paragraph_size > max_chunk_size and current_chunk:
            chunks.append('\n\n'.join(current_chunk))
            current_chunk = [paragraph]
            current_size = paragraph_size
        else:
            current_chunk.append(paragraph)
            current_size += paragraph_size

    if current_chunk:
        chunks.append('\n\n'.join(current_chunk))

    return chunks
