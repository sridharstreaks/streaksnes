"""Build a playable expansion from one brief and verify it before export."""

import json
import os
import re

from . import adapters, ai, completion
from .project import ForgeError


def clean_brief(brief):
    if not isinstance(brief, str) or not 1 <= len(brief.strip()) <= 800:
        raise ForgeError('Describe the expansion in 1–800 characters.')
    return brief.strip()


def profile(binary):
    match = adapters.identify(binary)
    if not match['adapter']:
        raise ForgeError('This cartridge has no prompt-to-level profile yet.')
    if match['variant'] != 'base':
        raise ForgeError('Open the original cartridge to generate an expansion.')
    adapter = adapters.get(match['adapter'])
    description = adapter.describe()
    if not description.get('generation_brief'):
        raise ForgeError('This cartridge has no prompt-to-level profile yet.')
    return adapter, description


def messages(adapter, brief):
    context = adapter.design_context()
    instruction = ('Design a new NES level that fits the selected ROM. Use the brief as design input. '
                   'Return one JSON object that matches the schema. Use only the available features. '
                   'Studio handles map placement, compilation, and playtesting.\n')
    return [{'role': 'system', 'content': instruction + json.dumps(context, separators=(',', ':'))},
            {'role': 'user', 'content': clean_brief(brief)}]


def prompt(binary, brief):
    adapter, _ = profile(binary)
    request = messages(adapter, brief)
    return {'prompt': request[0]['content'] + '\n\nLevel brief\n' + request[1]['content'],
            'schema': adapter.design_context()['schema']}


def parse_design(adapter, text):
    fenced = re.fullmatch(r'```(?:json)?\s*(.*?)\s*```', text.strip(), re.DOTALL | re.IGNORECASE)
    try:
        design = json.loads(fenced[1] if fenced else text)
    except (ValueError, RecursionError) as error:
        raise ForgeError('Paste a complete design JSON object.') from error
    return adapter.validate_design(design)


def generate(binary, brief):
    adapter, description = profile(binary)

    planner = 'local'
    plan = None
    if isinstance(brief, dict):
        plan = adapter.validate_design(brief)
        planner = 'supplied design'
    elif isinstance(brief, str) and brief.lstrip().startswith(('{', '```')):
        if len(brief) > 2400:
            raise ForgeError('Design JSON must fit within 2,400 characters.')
        plan = parse_design(adapter, brief)
        planner = 'supplied design'
    else:
        brief = clean_brief(brief)
        key, model = os.environ.get('OPENAI_API_KEY'), ai.configured_model()
        if key and model:
            try:
                answer = ai.complete(key, model, messages(adapter, brief), max_tokens=420)
                plan = parse_design(adapter, answer)
                planner = 'configured model'
            except ForgeError:
                planner = 'local fallback'

    errors = []
    for variation in range(2):
        stage = adapter.generate_stage(brief if plan is None else None, plan, variation=variation)
        base, target, patch, report = adapter.build_extension(stage, binary)
        tested = completion.run(target, description['completion_profile'])
        if tested['status'] == 'verified':
            return stage, base, target, patch, {**report, 'planner': planner, 'candidates_tested': variation + 1}, tested
        errors.append(tested.get('checkpoint', tested['status']))
    raise ForgeError(f'Both generated layouts stopped during playtesting at {errors[-1]}. Try a different location or layout brief.')
