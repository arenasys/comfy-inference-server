import lark

prompt_grammar = lark.Lark(r"""
!start: (prompt | /[\[\]:]/+)*
prompt: (scheduled | lora | plain | WHITESPACE)*
scheduled: "[" [prompt ":"] prompt ":" [_WHITESPACE] step_specifier [_WHITESPACE]"]"
step_specifier: NUMBER
lora: "<" "lora" ":" filename [ ":" [_WHITESPACE] NUMBER [_WHITESPACE] ] ">"
WHITESPACE: /\s+/
_WHITESPACE: /\s+/
plain: /[^\\\[\]<>:|]+/
filename: /[^<>:|\\]+/
%import common.SIGNED_NUMBER -> NUMBER
""")


def _collect_loras(node, out):
    if isinstance(node, lark.Tree):
        if node.data == "lora":
            name = str(node.children[0].children[0])
            strength = 1.0
            if len(node.children) > 1 and node.children[1] is not None:
                strength = float(node.children[1])
            out.append((name, strength))
        else:
            for c in node.children:
                _collect_loras(c, out)


def _is_triggered(specifier, step, total):
    specifier = float(specifier)
    if specifier < 1.0:
        return specifier < (step + 1) / total
    return specifier < (step + 1)


def _parse(node, step, total):
    if isinstance(node, lark.Token):
        return str(node)
    if not isinstance(node, lark.Tree):
        return str(node)

    if node.data == "lora":
        return ""

    if node.data == "scheduled":
        if len(node.children) == 3:
            prompt_a = node.children[0]
            prompt_b = node.children[1]
        else:
            prompt_a = None
            prompt_b = node.children[0]
        specifier = node.children[-1].children[0]
        active = prompt_b if _is_triggered(specifier, step, total) else prompt_a
        return _parse(active, step, total) if active is not None else ""

    return "".join(_parse(c, step, total) for c in node.children)


def parse_prompt(prompt, steps):
    if not prompt or not prompt.strip():
        return ([{"prompt": "", "start_percent": 0.0, "end_percent": 1.0}], [])

    tree = prompt_grammar.parse(prompt)

    loras_raw = []
    _collect_loras(tree, loras_raw)
    seen = set()
    loras = []
    for name, strength in loras_raw:
        if name not in seen:
            seen.add(name)
            loras.append((name, strength))

    schedule = []
    seg_start = 0
    seg_text = _parse(tree, 0, steps).strip()
    for step in range(1, steps):
        text = _parse(tree, step, steps).strip()
        if text != seg_text:
            schedule.append({
                "prompt": seg_text,
                "start_percent": seg_start / steps,
                "end_percent": step / steps,
            })
            seg_start = step
            seg_text = text
    schedule.append({
        "prompt": seg_text,
        "start_percent": seg_start / steps,
        "end_percent": 1.0,
    })

    return (schedule, loras)
