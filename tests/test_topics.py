import copy

from caroline.topics import check, json_schema, load_topics, render, topic_ids, validate_result

SEED = load_topics()


def mutate(fn):
    tax = copy.deepcopy(SEED)
    fn(tax)
    return check(tax)


def topic(tax, tid):
    return next(t for t in tax["topics"] if t["id"] == tid)


def test_seed_taxonomy_has_no_gaps():
    assert check(SEED) == []


def test_adding_a_topic_without_boundaries_is_rejected():
    def add(tax):
        tax["topics"].append({"id": "Knowledge/Music", "status": "active", "definition": "Music, albums and instruments.",
                              "include": ["albums"], "exclude": [], "examples": [{"title": "One"}]})
    errs = mutate(add)
    assert any("no boundary" in e for e in errs) and any("at least 2 examples" in e for e in errs)


def test_one_sided_boundary_is_rejected():
    def add(tax):
        tax["topics"].append({"id": "Knowledge/Music", "status": "active", "definition": "Music, albums and instruments.",
                              "include": ["albums"], "exclude": [{"when": "a film soundtrack", "goto": "Hobbies/Cinema"}],
                              "examples": [{"title": "One"}, {"title": "Two"}]})
    errs = mutate(add)
    assert any("one-sided boundary: Knowledge/Music sends notes to Hobbies/Cinema" in e for e in errs)


def test_two_sided_boundary_is_accepted():
    def add(tax):
        tax["topics"].append({"id": "Knowledge/Music", "status": "active", "definition": "Music, albums and instruments.",
                              "include": ["albums"], "exclude": [{"when": "a film soundtrack", "goto": "Hobbies/Cinema"}],
                              "examples": [{"title": "One"}, {"title": "Two"}]})
        topic(tax, "Hobbies/Cinema")["exclude"].append({"when": "a music album or instrument", "goto": "Knowledge/Music"})
    assert mutate(add) == []


def test_dangling_duplicate_unsafe_and_deprecated_rules():
    assert any("unknown or inactive" in e for e in mutate(lambda t: topic(t, "Hobbies/Games")["exclude"].append({"when": "x", "goto": "Nope/Missing"})))
    assert any("duplicate topic id" in e for e in mutate(lambda t: t["topics"].append(copy.deepcopy(t["topics"][0]))))
    assert any("unsafe" in e for e in mutate(lambda t: topic(t, "Hobbies/Games").update(id="../escape")))
    assert any("merged_into" in e for e in mutate(lambda t: topic(t, "Knowledge/Life").update(status="deprecated")))
    assert any("fallback" in e for e in mutate(lambda t: t.update(fallback="Hobbies/Games")))


def test_render_and_schema_follow_the_data():
    text, schema = render(SEED), json_schema(SEED)
    for tid in topic_ids(SEED):
        assert tid in text and tid in schema
    assert SEED["fallback"] in schema


def test_model_answers_are_revalidated():
    ok = {"topic": "Hobbies/Cinema", "form": "media-tip", "action": "archive", "confidence": "high", "summary": "x" * 60}
    assert validate_result(ok, SEED) == []
    bad = dict(ok, topic="Made/Up", form="banana", action="delete", confidence="sure", secondary_topics=["Also/Made"])
    assert len(validate_result(bad, SEED)) == 5
    assert validate_result(dict(ok, topic=SEED["fallback"]), SEED) == ["fallback topic needs a proposed_topic"]
