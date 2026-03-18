"""
services/bpmn_parser.py
Parses a BPMN 2.0 XML file and returns an ordered list of steps
by following sequence flows from the StartEvent to the EndEvent.
This structured list is injected into the GPT-4o prompt so the model
knows the EXACT order of operations — no guessing from the image.
"""

from lxml import etree
from typing import Optional


# All BPMN 2.0 namespaces we may encounter
BPMN_NS = [
    "http://www.omg.org/spec/BPMN/20100524/MODEL",
    "http://www.omg.org/spec/BPMN/2.0",
    "http://www.activiti.org/bpmn",
]

TASK_TAGS = {
    "task", "userTask", "serviceTask", "manualTask",
    "scriptTask", "sendTask", "receiveTask",
    "businessRuleTask", "callActivity", "subProcess",
}

GATEWAY_TAGS = {
    "exclusiveGateway", "parallelGateway", "inclusiveGateway",
    "eventBasedGateway", "complexGateway",
}


def _ns(tag: str, ns: str) -> str:
    return f"{{{ns}}}{tag}"


def _find_ns(root, tag: str):
    """Find all elements matching tag across all known namespaces."""
    results = []
    for ns in BPMN_NS:
        results.extend(root.iter(_ns(tag, ns)))
    # Also try without namespace
    results.extend(root.iter(tag))
    return results


def _get_name(elem) -> str:
    return (elem.get("name") or "").strip()


def _get_id(elem) -> str:
    return (elem.get("id") or "").strip()


def _detect_ns(root) -> Optional[str]:
    """Detect which BPMN namespace the file uses."""
    for ns in BPMN_NS:
        if root.find(f"{{{ns}}}process") is not None:
            return ns
        for child in root:
            if child.tag.startswith(f"{{{ns}}}"):
                return ns
    return None


class BpmnStep:
    def __init__(self, element_id: str, name: str, element_type: str, lane: str, is_gateway: bool):
        self.element_id = element_id
        self.name = name
        self.element_type = element_type  # e.g. "userTask", "exclusiveGateway"
        self.lane = lane                  # swim-lane actor name
        self.is_gateway = is_gateway
        self.outgoing_labels: list[str] = []  # condition labels on outgoing flows


def parse_bpmn(xml_content: bytes) -> list[BpmnStep]:
    """
    Parse BPMN XML bytes and return steps in flow order (Start → End).
    Returns an empty list if parsing fails.
    """
    try:
        root = etree.fromstring(xml_content)
    except Exception:
        return []

    ns = _detect_ns(root)
    prefix = f"{{{ns}}}" if ns else ""

    # ── Collect all elements by ID ─────────────────────────────────────
    elements: dict[str, etree._Element] = {}
    for elem in root.iter():
        eid = elem.get("id")
        if eid:
            elements[eid] = elem

    # ── Build lane membership map: element_id → lane name ──────────────
    lane_map: dict[str, str] = {}
    for lane_elem in root.iter():
        local = lane_elem.tag.split("}")[-1] if "}" in lane_elem.tag else lane_elem.tag
        if local == "lane":
            lane_name = _get_name(lane_elem)
            for ref_elem in lane_elem.iter():
                ref_local = ref_elem.tag.split("}")[-1] if "}" in ref_elem.tag else ref_elem.tag
                if ref_local == "flowNodeRef":
                    lane_map[ref_elem.text.strip()] = lane_name

    # ── Collect sequence flows ──────────────────────────────────────────
    # flows: source_id → list of (target_id, condition_label)
    flows: dict[str, list[tuple[str, str]]] = {}
    for sf in root.iter():
        local = sf.tag.split("}")[-1] if "}" in sf.tag else sf.tag
        if local == "sequenceFlow":
            src = sf.get("sourceRef", "")
            tgt = sf.get("targetRef", "")
            label = _get_name(sf)
            # Also check conditionExpression child
            if not label:
                for child in sf:
                    child_local = child.tag.split("}")[-1] if "}" in child.tag else child.tag
                    if child_local == "conditionExpression":
                        label = (child.text or "").strip()[:50]
            flows.setdefault(src, []).append((tgt, label))

    # ── Find start event ───────────────────────────────────────────────
    start_ids = []
    for elem in root.iter():
        local = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
        if local == "startEvent":
            start_ids.append(_get_id(elem))

    if not start_ids:
        return []

    # ── BFS / DFS traversal following sequence flows ───────────────────
    visited: set[str] = set()
    ordered_steps: list[BpmnStep] = []
    queue = [start_ids[0]]

    while queue:
        current_id = queue.pop(0)
        if current_id in visited:
            continue
        visited.add(current_id)

        elem = elements.get(current_id)
        if elem is None:
            continue

        local = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
        is_task = local in TASK_TAGS
        is_gateway = local in GATEWAY_TAGS
        is_end = local == "endEvent"
        is_start = local == "startEvent"

        if is_task or is_gateway:
            name = _get_name(elem)
            lane = lane_map.get(current_id, "")

            step = BpmnStep(
                element_id=current_id,
                name=name,
                element_type=local,
                lane=lane,
                is_gateway=is_gateway,
            )

            # Collect outgoing condition labels for gateways
            if is_gateway:
                for tgt_id, label in flows.get(current_id, []):
                    if label:
                        step.outgoing_labels.append(label)

            ordered_steps.append(step)

        # Enqueue successors
        for tgt_id, _ in flows.get(current_id, []):
            if tgt_id not in visited:
                queue.append(tgt_id)

    return ordered_steps


def format_for_prompt(steps: list[BpmnStep]) -> str:
    """
    Format the parsed steps into a numbered text block for injection
    into the GPT-4o prompt. This anchors the model to the correct order.
    """
    if not steps:
        return ""

    lines = [
        "=== BPMN STRUCTURE (use this as the AUTHORITATIVE step order) ===",
        "Follow this sequence exactly. Do NOT reorder steps.\n",
    ]

    op_num = 1
    gateway_stack: list[str] = []  # track open gateways for sub-labeling
    sub_letter_counter: dict[int, int] = {}  # op_num → sub-letter index

    i = 0
    while i < len(steps):
        step = steps[i]

        if step.is_gateway:
            # Gateways become branching annotations, not separate op rows
            branch_labels = step.outgoing_labels or ["Oui", "Non"]
            lines.append(f"  [GATEWAY: {step.name or 'Decision'} — branches: {', '.join(branch_labels)}]")
            # Next N tasks after a gateway get sub-letters of the current op
            gateway_stack.append(str(op_num - 1))
        else:
            lane = step.lane or "?"
            name = step.name or step.element_type

            # If we're currently inside a gateway branch, use sub-letter
            if gateway_stack and sub_letter_counter.get(len(gateway_stack), 0) < 6:
                parent_num = gateway_stack[-1]
                idx = sub_letter_counter.get(len(gateway_stack), 0)
                sub_label = chr(ord('a') + idx)
                sub_letter_counter[len(gateway_stack)] = idx + 1
                num_label = f"{parent_num}.{sub_label}"
                # Pop gateway once we've assigned enough branches
                if idx >= len(steps[i - 1].outgoing_labels if i > 0 and steps[i-1].is_gateway else []) - 1:
                    gateway_stack.pop()
                    sub_letter_counter.pop(len(gateway_stack) + 1, None)
            else:
                num_label = str(op_num)
                op_num += 1

            lines.append(f"  Step {num_label} | Actor: {lane} | Task: {name}")

        i += 1

    lines.append("\n=== END OF BPMN STRUCTURE ===")
    return "\n".join(lines)


def extract_processes_from_bpmn(xml_string: str) -> list:
    """
    Reads raw BPMN XML and extracts a list of all processes and pools.
    This is used by the frontend to display selectable cards for the user.
    """
    try:
        # Handle both string and bytes
        if isinstance(xml_string, str):
            root = etree.fromstring(xml_string.encode('utf-8'))
        else:
            root = etree.fromstring(xml_string)
            
        # 1. Map Process IDs to Human-Readable Participant (Pool) names
        process_map = {}
        for elem in root.iter():
            local = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
            if local == "participant":
                pref = elem.get("processRef")
                pname = elem.get("name")
                if pref and pname:
                    process_map[pref] = pname

        # 2. Extract all processes
        processes = []
        for elem in root.iter():
            local = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
            if local == "process":
                pid = elem.get("id")
                # Prioritize the Pool name, fallback to Process name, fallback to ID
                name = process_map.get(pid) or elem.get("name") or f"Processus {pid}"
                
                # Only include processes that actually have tasks/elements inside them
                if len(elem) > 0:
                    processes.append({
                        "id": pid,
                        "title": name.strip()
                    })
        
        return processes
    except Exception as e:
        print(f"Error parsing BPMN for processes: {e}")
        return []