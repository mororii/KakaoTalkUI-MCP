"""Room aliases for the dev tools: "@SELF", "@R1" ... in arguments become real names, and real names
in printed output become "<SELF>", "<R1>" ... The names live in dev/private (never shipped)."""
import json
from pathlib import Path

PRIVATE = Path(__file__).resolve().parent / 'private'


def aliases():
    names = {}
    path = PRIVATE / 'rooms.json'
    if path.is_file():
        names.update(json.loads(path.read_text(encoding='utf-8')))
    self_path = PRIVATE / 'self_room.txt'
    if self_path.is_file():
        names['SELF'] = self_path.read_text(encoding='utf-8').strip()
    return names


def substitute(value, names=None):
    names = aliases() if names is None else names
    if isinstance(value, str):
        for key in sorted(names, key=len, reverse=True):
            value = value.replace('@' + key, names[key])
        return value
    if isinstance(value, list):
        return [substitute(item, names) for item in value]
    if isinstance(value, dict):
        return {substitute(key, names): substitute(item, names) for key, item in value.items()}
    return value


def mask(text, names=None):
    names = aliases() if names is None else names
    for key in sorted(names, key=lambda k: len(names[k]), reverse=True):
        if names[key]:
            text = text.replace(names[key], f'<{key}>')
    return text
