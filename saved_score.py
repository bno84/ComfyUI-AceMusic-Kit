"""Saved ABC for YuE2 and ACE Music V1 Flash, plus the latter's YAML plan.

The native planner returns text at execution time. A queued workflow only
contains links, so the saver copies both strings into its workflow properties
and writes independent FLAC comments for hosts that omit workflows.
"""

PROPERTY = "acemusic_abc"
TAG = "ACEMUSIC_ABC"
PLAN_PROPERTY = "acemusic_plan"
LABEL_PROPERTY = "acemusic_label"
PLAN_TAG = "ACEMUSIC_PLAN"
BUNDLE = "bno84.SaveAceMusicFlacAbcPlan"
LEGACY_PROPERTY = "yue2_abc"
LEGACY_TAG = "YUE2_ABC"
LEGACY_BUNDLE = "bno84.SaveYuE2Bundle"


def _subgraphs(workflow):
    return {graph.get("id"): graph for graph in (workflow.get("definitions") or {}).get("subgraphs") or []
            if isinstance(graph, dict)}


def find_node(workflow, unique_id):
    """The workflow node for a compiled execution ID; "31:6" is node 6 inside subgraph node 31.

    A node inside a subgraph is its definition's node, shared by every instance of that subgraph.
    """
    if not isinstance(workflow, dict):
        return None
    subgraphs = _subgraphs(workflow)
    nodes, node = workflow.get("nodes") or [], None
    for part in str(unique_id).split(":"):
        if node is not None:
            graph = subgraphs.get(node.get("type"))
            if graph is None:
                return None
            nodes = graph.get("nodes") or []
        node = next((n for n in nodes if isinstance(n, dict) and str(n.get("id")) == part), None)
        if node is None:
            return None
    return node


def embed_abc(extra_pnginfo, unique_id, abc, plan="", label=""):
    """Record the score on the save node in the workflow about to be saved. False when there is none."""
    workflow = extra_pnginfo.get("workflow") if isinstance(extra_pnginfo, dict) else None
    node = find_node(workflow, unique_id)
    if node is None:
        return False
    properties = node.get("properties")
    if not isinstance(properties, dict):
        properties = node["properties"] = {}
    properties[PROPERTY] = abc
    for key, value in ((PLAN_PROPERTY, plan), (LABEL_PROPERTY, label)):
        if value:
            properties[key] = value
        else:
            properties.pop(key, None)
    return True


def _bundles(workflow):
    graphs = [workflow, *_subgraphs(workflow).values()]
    for graph in graphs:
        for node in graph.get("nodes") or []:
            if isinstance(node, dict) and node.get("type") in (BUNDLE, LEGACY_BUNDLE):
                yield node


def tag_abc(tags):
    """The ACE Music or legacy YuE2 score comment; ``tags`` has lowercase keys."""
    for name in (TAG, LEGACY_TAG):
        abc = tags.get(name.lower()) if isinstance(tags, dict) else None
        if isinstance(abc, str) and abc.strip():
            return abc
    return None


def workflow_abc(workflow):
    """The score a save node recorded in a saved workflow, or None.

    Queuing strips earlier scores, so one found here is from the run that saved the file.
    """
    if not isinstance(workflow, dict):
        return None
    for node in _bundles(workflow):
        properties = node.get("properties")
        if not isinstance(properties, dict):
            continue
        # Prefer the node's own dialect in mixed ACE Music / YuE2 workflows.
        names = (LEGACY_PROPERTY, PROPERTY) if node.get("type") == LEGACY_BUNDLE else (PROPERTY, LEGACY_PROPERTY)
        for name in names:
            abc = properties.get(name)
            if isinstance(abc, str) and abc.strip():
                return abc
    return None


def strip_abc(workflow):
    """Remove scores from earlier runs from every save node. Returns how many were removed."""
    if not isinstance(workflow, dict):
        return 0
    removed = 0
    for node in _bundles(workflow):
        properties = node.get("properties")
        if isinstance(properties, dict):
            names = [name for name in (PROPERTY, LEGACY_PROPERTY, PLAN_PROPERTY, LABEL_PROPERTY) if name in properties]
            for name in names:
                del properties[name]
            removed += bool(names)
    return removed


def strip_queued(json_data):
    """On-prompt handler: strip the queued workflow before any node runs."""
    extra = (json_data.get("extra_data") or {}).get("extra_pnginfo") if isinstance(json_data, dict) else None
    if isinstance(extra, dict):
        strip_abc(extra.get("workflow"))
    return json_data

def workflow_plan(workflow, abc):
    """Only restore a plan paired with the same score, never another branch's plan."""
    if not isinstance(workflow, dict):
        return ""
    for node in _bundles(workflow):
        props = node.get("properties")
        if node.get("type") == BUNDLE and isinstance(props, dict) and props.get(PROPERTY) == (abc or ""):
            plan = props.get(PLAN_PROPERTY)
            if isinstance(plan, str):
                return plan
    return ""
