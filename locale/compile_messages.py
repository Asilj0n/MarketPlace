"""Compile locale/*/LC_MESSAGES/django.po into django.mo, without needing GNU gettext installed.

Django's own `manage.py compilemessages` needs the gettext tools, which Windows doesn't have by
default. After editing a .po file, run:

    python locale/compile_messages.py
"""
import ast
import struct
from pathlib import Path


def parse_po(path):
    """Return {msgid: msgstr}; plural entries use 'singular\\0plural' -> 'form0\\0form1\\0...'."""
    messages = {}
    entry = {}
    field = None

    def finish():
        if 'msgid' in entry:
            key = entry['msgid']
            if 'msgid_plural' in entry:
                key += '\0' + entry['msgid_plural']
                forms = [entry[k] for k in sorted(entry) if k.startswith('msgstr[')]
                value = '\0'.join(forms)
            else:
                value = entry.get('msgstr', '')
            if value.replace('\0', ''):  # skip untranslated entries
                messages[key] = value
        entry.clear()

    for raw in Path(path).read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#'):
            if not line:
                finish()
                field = None
            continue
        if line.startswith('"'):
            entry[field] += ast.literal_eval(line)
            continue
        keyword, _, rest = line.partition(' ')
        if keyword == 'msgid' and 'msgid' in entry and field != 'msgid':
            finish()
        field = keyword
        entry[field] = ast.literal_eval(rest)
    finish()
    return messages


def write_mo(messages, path):
    keys = sorted(messages)
    ids = [k.encode('utf-8') for k in keys]
    strs = [messages[k].encode('utf-8') for k in keys]
    header_size = 7 * 4
    table_size = len(keys) * 8
    ids_start = header_size + 2 * table_size
    id_offsets, offset = [], ids_start
    for item in ids:
        id_offsets.append((len(item), offset))
        offset += len(item) + 1
    str_offsets = []
    for item in strs:
        str_offsets.append((len(item), offset))
        offset += len(item) + 1
    out = struct.pack('<7I', 0x950412de, 0, len(keys), header_size, header_size + table_size, 0, 0)
    out += b''.join(struct.pack('<2I', *pair) for pair in id_offsets)
    out += b''.join(struct.pack('<2I', *pair) for pair in str_offsets)
    out += b''.join(item + b'\0' for item in ids)
    out += b''.join(item + b'\0' for item in strs)
    Path(path).write_bytes(out)


if __name__ == '__main__':
    for po in Path(__file__).resolve().parent.glob('*/LC_MESSAGES/*.po'):
        messages = parse_po(po)
        write_mo(messages, po.with_suffix('.mo'))
        print(f'{po.parent.parent.name}: {len(messages) - 1} messages -> {po.with_suffix(".mo").name}')
