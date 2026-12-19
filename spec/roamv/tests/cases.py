"""Manifest cases shared by the tests and by the files under conformance/. Nothing here is a test.

FIELD cases change one value of examples/summary/manifest.json. EDIT cases need several changes.
LITERAL cases put a number into one field that only the bytes of a file can spell. VALID cases must
pass the JSON, schema and semantic levels. UNSUPPORTED cases need an extension no reader here has.
JSON cases are byte strings that a strict parser must reject, FILES are whole files that parse and
are not manifests. TEXT cases are manifests whose sheet text is published.

Where it can be done, an invalid case breaks one rule and keeps every other, so that a reader
without that rule gives a different answer.
"""

from copy import deepcopy
import re

ZERO, HALF, ONE, TWO = ({"n": n, "d": d} for n, d in (("0", "1"), ("1", "2"), ("1", "1"), ("2", "1")))
THREE_QUARTERS = {"n": "3", "d": "4"}

# (path, value, expected error code); a code of "schema" means the schema level rejects it
FIELD = [
    (("samples", "first", "stream"), "absent", "dangling_reference"),
    (("samples", "first", "native", "pts"), 0, "schema"),
    (("samples", "first", "native", "pts"), "0\n", "schema"),
    (("samples", "first", "time", "n"), "-0", "schema"),
    (("samples", "first", "time", "d"), "0", "schema"),
    (("samples", "first", "time", "d"), "2", "rational_not_reduced"),
    (("samples", "last", "time"), {"n": "1", "d": "2"}, "mapped_time"),
    (("samples", "last", "native", "ordinal"), "0", "duplicate_native_sample"),
    (("samples", "tone-window", "native", "count"), "-1", "schema"),
    (("time_maps", "video-time", "end_pts"), "12000", "mapping_outside_domain"),
    (("time_maps", "video-time", "uncertainty"), {"n": "1", "d": "100"}, "uncertainty_bound"),
    (("spans", "whole", "end"), {"n": "0", "d": "1"}, "interval_order"),
    (("spans", "whole", "children"), ["whole"], "span_cycle"),
    (("assets", "source", "location", "path"), "../source.mp4", "asset_path"),
    (("assets", "source", "location", "path"), "media/../source.mp4", "asset_path"),
    (("assets", "source", "location", "path"), "manifest.json", "self_hash"),
    (("assets", "source", "location"), {"uri": "https://example.invalid/\nsource.mp4"}, "schema"),
    (("assets", "first-image", "media_type"), "IMAGE/PNG", "schema"),
    (("processes", "render", "inputs"), ["sheet-image"], "asset_cycle"),
    (("assets", "sheet-text", "media_type"), "application/octet-stream", "sheet_assets"),
    (("sheets", "overview", "layout", "columns"), 3, "sheet_dimensions"),
    (("sheets", "overview", "tiles", 1, "cell"), 2, "tile_cell"),
    (("sheets", "overview", "tiles", 1, "content_rect"), [0, 0, 161, 90], "content_rect"),
    (("sheets", "overview", "tiles", 1, "source_rect"), [0, 0, 161, 90], "source_rect"),
    (("sheets", "overview", "selection", "tile_budget"), 1, "tile_budget"),
    (("sheets", "overview", "selection", "unmet"), ["event omitted"], "schema"),
    (("coverage", "video-preview", "max_selected_gap"), {"n": "1", "d": "100"}, "coverage_gap"),
    (("coverage", "video-preview", "analysis"), "sampled", "schema"),
    (("processes", "index", "inputs"), [], "index_input"),
    (("samples", "first", "process"), "describe", "index_process"),
    (("assets", "source", "location"), {"uri": "https://example.invalid/source.mp4"}, "local_asset_required"),
    (("time_maps", "video-time", "start_pts"), "20000", "mapping_domain"),
    (("streams", "video", "time_base"), None, "missing_time_base"),
    (("assets", "first-image", "media_type"), "image/jpeg", "preview_encoding"),
    (("processes", "extract", "inputs"), [], "preview_source"),
    (("processes", "render", "inputs"), ["first-image"], "render_input"),
    (("sheets", "overview", "render_process"), "extract", "render_process"),
    (("samples", "first", "stream"), "audio", "sample_kind"),
    (("coverage", "video-preview", "selected_samples"), ["last", "first"], "selection_order"),
    (("coverage", "video-preview", "selected_samples"), ["first", "tone-window"], "sample_scope"),
    (("required_extensions",), ["org.example.absent.v1"], "extension_payload_missing"),
    # structure: one case for each kind of rule the schema holds
    (("samples", "first", "not_a_field"), 1, "schema"),
    (("samples", "first", "time_basis"), "guessed", "schema"),
    (("format",), "ROAMX", "schema"),
    (("assets", "source", "location"), {"path": "media/source.mp4", "uri": "https://example.invalid/a"}, "schema"),
    (("assets", "source", "location"), {}, "schema"),
    (("sheets", "overview", "layout", "gap"), -1, "schema"),
    (("spans", "whole", "streams"), ["video", "video"], "schema"),
    (("sheets", "overview", "tiles"), [{"cell": 0, "sample": "first", "content_rect": [0, 0, 160, 90],
                                        "source_rect": None}], "schema"),
    (("assets", "source", "location"), {"uri": "https://example.invalid/a\u0085b"}, "schema"),
    (("assets", "source", "location"), {"uri": "https://example.invalid/a\ufeffb"}, "schema"),
    (("assets", "source", "location"), {"uri": "https://example.invalid/a\u00a0b"}, "schema"),
    # references and rules that no other case breaks
    (("spans", "whole", "process"), "absent", "dangling_reference"),
    (("sheets", "overview", "image"), "absent", "dangling_reference"),
    (("annotations", "tone", "targets"), [{"type": "sample", "id": "absent"}], "dangling_reference"),
    (("assets", "source", "location", "path"), "media/sou\u0085rce.mp4", "asset_path"),
    (("assets", "source", "location", "path"), "/media/source.mp4", "asset_path"),
    (("assets", "source", "location", "path"), "media\\source.mp4", "asset_path"),
    (("coverage", "video-preview", "issues", 0, "interval"),
     {"start": {"n": "1", "d": "1"}, "end": {"n": "0", "d": "1"}}, "interval_order"),
    (("time_maps", "video-time", "start_pts"), "1", "mapping_outside_domain"),
    (("assets", "sheet-image", "media_type"), "image/jpeg", "sheet_assets"),
    (("streams", "video", "process"), "describe", "index_process"),
    # each remaining form that a path may not take, and a source that an embedded package lacks
    (("assets", "source", "location", "path"), "media//source.mp4", "asset_path"),
    (("assets", "source", "location", "path"), "./media/source.mp4", "asset_path"),
    (("assets", "source", "location", "path"), "media/c:source.mp4", "asset_path"),
    (("assets", "source", "location", "path"), "media/sou\u0007rce.mp4", "asset_path"),
    (("assets", "source", "location"), {"unavailable": "withheld"}, "local_asset_required"),
    (("time_maps", "video-time", "uncertainty"), None, "uncertainty_bound"),
    (("samples", "first", "stream"), "whole", "dangling_reference"),  # the ID of a span, not of a stream
    (("time_maps", "video-time", "rate"), {"n": "2", "d": "2"}, "rational_not_reduced"),
]

# (path, the number as written, expected error code): the value of a number is its exact decimal value
LITERAL = [
    (("sheets", "overview", "layout", "columns"), "2.0000000000000000000000000001", "schema"),
    (("streams", "video", "locator", "index"), "1e-400", "schema"),
    (("sheets", "overview", "layout", "gap"), "2.5", "schema"),
    (("sheets", "overview", "layout", "tile_width"), "1e10", "schema"),
]


def set_field(manifest, path, value):
    target = manifest
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value


def _still(m):
    """Add an image stream over the first preview, with one sample inside the span."""
    m["processes"]["still-index"] = {"name": "image-index", "version": "1",
                                     "inputs": ["first-image"], "parameters": {}}
    m["streams"]["still"] = {"asset": "first-image", "kind": "image", "locator": {"kind": "whole_asset"},
                             "time_base": None, "dimensions": {"width": 160, "height": 90},
                             "acquisition": "sparse", "process": "still-index"}
    m["samples"]["still"] = {"stream": "still", "native": {"kind": "image"}, "time": dict(HALF),
                             "time_basis": "provided", "uncertainty": None, "process": "still-index",
                             "image": "first-image"}
    m["spans"]["whole"]["streams"].append("still")
    return m["sheets"]["overview"]["tiles"]


def child_containment(m):
    m["spans"]["part"] = {"kind": "event", "start": dict(ZERO), "end": dict(TWO), "streams": ["video"],
                          "process": "describe"}
    m["spans"]["whole"]["children"] = ["part"]


def _coverage(span, stream, selected=(), gap=ONE):
    """A coverage record that no sheet references."""
    return {"span": span, "stream": stream, "analysis": "not_run", "analysis_process": None,
            "analyzed_samples": [], "analyzed_intervals": [], "selected_samples": list(selected),
            "max_selected_gap": dict(gap), "issues": []}


def _span(streams, start=ZERO, end=ONE, **more):
    return {"kind": "segment", "start": dict(start), "end": dict(end), "streams": list(streams),
            "process": "describe", **more}


def _frame(ordinal, pts, time):
    """A frame of the video stream, mapped through its time map when it has a PTS."""
    if pts is None:
        return {"stream": "video", "native": {"kind": "frame", "epoch": "0", "ordinal": ordinal, "pts": None},
                "time": None, "time_basis": "unknown", "time_map": None, "uncertainty": None, "process": "index"}
    return {"stream": "video", "native": {"kind": "frame", "epoch": "0", "ordinal": ordinal, "pts": pts},
            "time": dict(time), "time_basis": "mapped", "time_map": "video-time", "uncertainty": dict(ZERO),
            "process": "index"}


def coverage_stream(m):  # a record of its own, so that the rule about a sheet's coverage is not involved
    m["spans"]["sound"] = _span(["audio"])
    m["coverage"]["apart"] = _coverage("sound", "video")


def crop_requires_preview(m):
    del m["samples"]["first"]["image"]
    m["sheets"]["overview"]["tiles"][0]["source_rect"] = [0, 0, 10, 10]


def cell_order(m):
    first, last = m["sheets"]["overview"]["tiles"]
    first["cell"], last["cell"] = 1, 0


def image_stream(m):
    _still(m)
    m["streams"]["still"]["dimensions"] = {"width": 1, "height": 1}


def duplicate_tile_sample(m):
    for tile in _still(m):
        tile["sample"] = "still"


def missing_sheet_coverage(m):
    _still(m)[1]["sample"] = "still"
    m["coverage"]["video-preview"].update(selected_samples=["first"], max_selected_gap=dict(ONE))


def issue_outside_span(m):
    m["coverage"]["video-preview"]["issues"][0]["interval"]["end"] = dict(TWO)


def sample_outside_span(m):  # half-open: a sample at the span's end is outside it
    m["time_maps"]["video-time"]["end_pts"] = None
    m["samples"]["last"]["native"]["pts"] = "16384"
    m["samples"]["last"]["time"] = dict(ONE)


def mapping_overlap(m):
    m["time_maps"]["duplicate"] = deepcopy(m["time_maps"]["video-time"])


def mapping_source(m):
    m["samples"]["first"]["time_map"] = "audio-time"


def _same_time(m):
    m["samples"]["last"]["native"]["pts"] = "0"
    m["samples"]["last"]["time"] = dict(ZERO)
    m["coverage"]["video-preview"]["max_selected_gap"] = dict(ONE)


def tied_presentation_order(m):  # equal times keep presentation order; the coverage record follows the tiles
    _same_time(m)
    tiles = m["sheets"]["overview"]["tiles"]
    tiles[0]["sample"], tiles[1]["sample"] = "last", "first"
    m["coverage"]["video-preview"]["selected_samples"] = ["last", "first"]


def tile_time_order(m):
    tiles = m["sheets"]["overview"]["tiles"]
    tiles[0]["sample"], tiles[1]["sample"] = "last", "first"


def sheet_coverage(m):
    m["coverage"]["video-preview"].update(selected_samples=["first"], max_selected_gap=dict(ONE))


def unaligned_sample(m):  # a sample without a time cannot enter a chronological sheet
    m["samples"]["last"].update(time=None, time_basis="unknown", time_map=None, uncertainty=None)


def analysis_outside_span(m):
    m["coverage"]["video-preview"].update(analysis="all_samples", analysis_process="index",
                                          analyzed_intervals=[{"start": dict(ZERO), "end": dict(TWO)}])


def analysis_overlap(m):
    m["coverage"]["video-preview"].update(
        analysis="all_samples", analysis_process="index",
        analyzed_intervals=[{"start": dict(ZERO), "end": dict(ONE)}, {"start": dict(HALF), "end": dict(ONE)}])


def unsupported_extension(m):
    m["extensions"] = {"org.example.test.v1": {"axis": "alternate"}}
    m["required_extensions"] = ["org.example.test.v1"]


def coverage_of_a_stream_not_shown(m):  # a sheet may not reference coverage of a stream it does not display
    m["coverage"]["sound"] = {
        "span": "whole", "stream": "audio", "analysis": "not_run", "analysis_process": None,
        "analyzed_samples": [], "analyzed_intervals": [], "selected_samples": [],
        "max_selected_gap": dict(ONE), "issues": []}
    m["sheets"]["overview"]["selection"]["coverage"].append("sound")


def time_map_without_a_time_base(m):  # also when no sample is mapped through it
    del m["sheets"], m["coverage"], m["samples"]["first"], m["samples"]["last"]
    m["streams"]["video"]["time_base"] = None


def coverage_of_another_span(m):  # a sheet's coverage record is for the sheet's own span
    m["spans"]["half"] = {"kind": "event", "start": dict(ZERO), "end": dict(ONE), "streams": ["video", "audio"],
                          "process": "describe"}
    m["coverage"]["video-preview"]["span"] = "half"


def second_image_sample(m):  # the image stream's whole asset is one observation
    _still(m)
    m["samples"]["again"] = deepcopy(m["samples"]["still"])


def derived_asset_not_local(m):  # linked mode frees source assets only
    m["source_mode"] = "linked"
    m["assets"]["first-image"]["location"] = {"uri": "https://example.invalid/frame-1.png"}


def image_stream_locator(m):
    _still(m)
    m["streams"]["still"]["locator"] = {"kind": "container_track", "index": 0, "track_id": None}


def image_stream_over_text(m):
    _still(m)
    m["streams"]["still"]["asset"] = "sheet-text"
    m["processes"]["still-index"]["inputs"] = ["sheet-text"]
    del m["samples"]["still"]["image"]


def mapping_overlap_in_part(m):  # through an open end
    m["time_maps"]["later"] = {**deepcopy(m["time_maps"]["video-time"]), "start_pts": "8192", "end_pts": None}


def empty_mapping_domain(m):  # no sample is mapped through it
    m["time_maps"]["spare"] = {**deepcopy(m["time_maps"]["video-time"]), "epoch": "1",
                               "start_pts": "10", "end_pts": "10"}


def mapped_sample_without_pts(m):
    m["samples"]["first"]["native"]["pts"] = None


def time_map_of_another_epoch(m):
    m["time_maps"]["video-time"]["epoch"] = "1"


def cell_used_twice(m):
    m["sheets"]["overview"]["tiles"][1]["cell"] = 0


def presentation_order(m):  # the later ordinal has the earlier time
    m["samples"]["first"]["native"]["ordinal"] = "5"


def child_streams(m):
    m["spans"]["outer"] = _span(["video"], children=["whole"])


def audio_range_named_twice(m):
    m["samples"]["tone-again"] = deepcopy(m["samples"]["tone-window"])


def _second_range(m, pts, time):
    again = deepcopy(m["samples"]["tone-window"])
    again["native"].update(count="24000", pts=pts)
    again["time"] = dict(time)
    m["samples"]["tone-half"] = again


def contradictory_locator(m):  # two ranges from one index, and two timestamps for it; the times agree
    _second_range(m, "480", ZERO)
    m["samples"]["tone-half"].update(time_basis="provided", time_map=None)


def one_index_with_and_without_pts(m):
    _second_range(m, None, ZERO)
    m["samples"]["tone-half"].update(time_basis="provided", time_map=None)


def one_index_at_two_times(m):  # the same timestamp, and a time of its own
    _second_range(m, "0", {"n": "1", "d": "100"})
    m["samples"]["tone-half"].update(time_basis="provided", time_map=None)


def inverted_analysed_interval(m):
    m["coverage"]["video-preview"].update(analysis="all_samples", analysis_process="index",
                                          analyzed_intervals=[{"start": dict(ONE), "end": dict(ZERO)}])


def mapped_image_sample(m):  # an image has no PTS for a time map to take, even a map of its own stream
    _still(m)
    m["streams"]["still"]["time_base"] = dict(ONE)
    m["time_maps"]["still-time"] = {"stream": "still", "epoch": "0", "start_pts": None, "end_pts": None,
                                    "rate": dict(ONE), "offset": dict(HALF), "uncertainty": None,
                                    "process": "still-index"}
    m["samples"]["still"].update(time_basis="mapped", time_map="still-time")


def _records(m, *indexes):
    """A data stream in the source, and one record sample for each index."""
    m["streams"]["telemetry"] = {"asset": "source", "kind": "data",
                                 "locator": {"kind": "container_track", "index": 2, "track_id": None},
                                 "time_base": None, "acquisition": "sparse", "process": "index"}
    for number, index in enumerate(indexes):
        m["samples"][f"reading-{number}"] = {
            "stream": "telemetry", "native": {"kind": "record", "epoch": "0", "index": index, "pts": None},
            "time": None, "time_basis": "unknown", "time_map": None, "uncertainty": None, "process": "index"}


def record_named_twice(m):
    _records(m, "0", "0")


def _analysed(m, sample):
    m["coverage"]["apart"] = {**_coverage("whole", "video"), "analysis": "sampled", "analysis_process": "index",
                              "analyzed_samples": [sample]}


def analysed_sample_of_another_stream(m):
    _analysed(m, "tone-window")


def analysed_sample_of_unknown_time(m):
    m["samples"]["untimed"] = _frame("2", None, None)
    _analysed(m, "untimed")


def shared_coverage_record_unequal(m):  # the second sheet shows another frame than the record lists
    m["samples"]["middle"] = _frame("1", "4096", {"n": "1", "d": "4"})
    m["sheets"]["again"] = deepcopy(m["sheets"]["overview"])
    m["sheets"]["again"]["tiles"][1]["sample"] = "middle"


def sheet_text_not_derived(m):
    m["assets"]["sheet-text"].update(role="source", origin="generated")


def sheet_image_not_derived(m):  # it keeps its process, so its lineage is unchanged
    m["assets"]["sheet-image"].update(role="source", origin="generated")


def two_coverage_records_for_one_stream(m):
    m["coverage"]["again"] = deepcopy(m["coverage"]["video-preview"])
    m["sheets"]["overview"]["selection"]["coverage"].append("again")


def gap_without_selected_samples(m):  # then it is the length of the span
    m["coverage"]["sound"] = _coverage("whole", "audio", gap=HALF)


def sheet_issue_outside_span(m):
    m["sheets"]["overview"]["issues"].append(
        {"code": "note", "detail": "Reaches past the span.", "interval": {"start": dict(ZERO), "end": dict(TWO)}})


def span_without_duration(m):
    m["spans"]["instant"] = _span(["video"], start=ONE, end=ONE)


def asset_cycle_alone(m):
    m["processes"]["render"]["inputs"].append("sheet-image")


def sample_kind_alone(m):
    m["samples"]["odd"] = {**_frame("0", None, None), "stream": "audio"}


def mapped_time_alone(m):  # 4096 ticks of 1/16384 s are a quarter of a second
    m["samples"]["middle"] = _frame("1", "4096", {"n": "1", "d": "3"})


def sample_scope_alone(m):
    m["coverage"]["apart"] = _coverage("whole", "video", ["tone-window"])


def sample_at_span_end(m):  # half-open
    m["spans"]["before-last"] = _span(["video"], end=THREE_QUARTERS)
    m["coverage"]["apart"] = _coverage("before-last", "video", ["last"], THREE_QUARTERS)


def unknown_time_in_coverage(m):
    m["samples"]["untimed"] = _frame("2", None, None)
    m["coverage"]["apart"] = _coverage("whole", "video", ["untimed"])


def selection_out_of_time_order(m):
    m["coverage"]["apart"] = _coverage("whole", "video", ["last", "first"], THREE_QUARTERS)


def visual_sample(m):  # an audio range in a tile, with everything else that a sheet needs
    m["sheets"]["overview"]["tiles"][0]["sample"] = "tone-window"
    m["coverage"]["video-preview"]["selected_samples"] = ["last"]
    m["coverage"]["sound"] = _coverage("whole", "audio", ["tone-window"])
    m["sheets"]["overview"]["selection"]["coverage"].append("sound")


def missing_required_field(m):
    del m["samples"]["first"]["stream"]


def annotation_without_content(m):
    del m["annotations"]["tone"]["text"], m["annotations"]["tone"]["data"]


# a function is expected to fail with the code that is its name; a pair names another code
EDIT = [child_containment, coverage_stream, crop_requires_preview, cell_order, image_stream,
        duplicate_tile_sample, missing_sheet_coverage, issue_outside_span, sample_outside_span,
        mapping_overlap, mapping_source, tied_presentation_order, tile_time_order, sheet_coverage,
        unaligned_sample, analysis_outside_span, analysis_overlap,
        ("sheet_coverage", coverage_of_a_stream_not_shown), ("sheet_coverage", coverage_of_another_span),
        ("missing_time_base", time_map_without_a_time_base),
        ("duplicate_native_sample", second_image_sample),
        ("schema", missing_required_field), ("schema", annotation_without_content),
        ("local_asset_required", derived_asset_not_local),
        ("image_stream", image_stream_locator), ("image_stream", image_stream_over_text),
        ("mapping_overlap", mapping_overlap_in_part), ("mapping_domain", empty_mapping_domain),
        ("mapping_source", mapped_sample_without_pts), ("mapping_source", time_map_of_another_epoch),
        ("cell_order", cell_used_twice), presentation_order,
        ("child_containment", child_streams), ("duplicate_native_sample", audio_range_named_twice),
        contradictory_locator, ("sheet_assets", sheet_text_not_derived),
        ("sheet_coverage", two_coverage_records_for_one_stream),
        ("coverage_gap", gap_without_selected_samples), ("issue_outside_span", sheet_issue_outside_span),
        ("interval_order", span_without_duration), ("asset_cycle", asset_cycle_alone),
        ("sample_kind", sample_kind_alone), ("mapped_time", mapped_time_alone),
        ("sheet_assets", sheet_image_not_derived),
        ("sample_scope", sample_scope_alone), ("sample_outside_span", sample_at_span_end),
        ("unaligned_sample", unknown_time_in_coverage), ("selection_order", selection_out_of_time_order),
        visual_sample,
        ("contradictory_locator", one_index_with_and_without_pts),
        ("contradictory_locator", one_index_at_two_times),
        ("interval_order", inverted_analysed_interval), ("mapping_source", mapped_image_sample),
        ("duplicate_native_sample", record_named_twice),
        ("sample_scope", analysed_sample_of_another_stream),
        ("unaligned_sample", analysed_sample_of_unknown_time),
        ("sheet_coverage", shared_coverage_record_unequal)]


def edits():
    """(expected code, function) for every entry of EDIT."""
    return [entry if isinstance(entry, tuple) else (entry.__name__, entry) for entry in EDIT]


def large_times(m):
    """Times past the range that binary64 holds exactly."""
    offset = 9007199254740993
    for mapping in m["time_maps"].values():
        mapping["offset"] = {"n": str(offset), "d": "1"}
    for sample in m["samples"].values():
        time = sample["time"]
        time["n"] = str(int(time["n"]) + offset * int(time["d"]))
    span = m["spans"]["whole"]
    span["start"], span["end"] = {"n": str(offset), "d": "1"}, {"n": str(offset + 1), "d": "1"}
    m["coverage"]["video-preview"]["issues"][0]["interval"] = {"start": span["start"], "end": span["end"]}


def unknown_time_without_sheets(m):
    unaligned_sample(m)
    del m["sheets"], m["coverage"]


def unmeasured_uncertainty(m):
    m["time_maps"]["video-time"]["uncertainty"] = None
    for name in ("first", "last"):
        m["samples"][name]["uncertainty"] = None


def optional_extension(m):
    m["extensions"] = {"org.example.test.v1": {"axis": "alternate"}}


def open_annotation_data(m):
    m["annotations"]["tone"]["data"] = {"n": 0, "d": 0, "nested": [{"deep": [1.5, None, "text"]}]}


def audio_only(m):
    del m["streams"]["video"]


def image_only(m):
    asset = deepcopy(m["assets"]["first-image"])
    asset.update(role="source", origin="generated")
    asset.pop("process")
    for name in [key for key in m if key not in ("format", "version", "id", "revision", "time_unit",
                                                  "source_mode", "required_extensions")]:
        del m[name]
    m["assets"] = {"still": asset}
    m["streams"] = {"image": {"asset": "still", "kind": "image", "locator": {"kind": "whole_asset"},
                              "time_base": None, "dimensions": asset["dimensions"], "acquisition": "sparse",
                              "process": "index"}}
    m["processes"] = {"index": {"name": "image-index", "version": "1", "inputs": ["still"], "parameters": {}}}
    m["samples"] = {"one": {"stream": "image", "native": {"kind": "image"}, "time": None,
                            "time_basis": "unknown", "uncertainty": None, "process": "index", "image": "still"}}


def number_beyond_binary64(m):
    """A number no double can hold is still a JSON number; written into the file by `unquoted`."""
    m["annotations"]["tone"]["data"] = {"frequency_hz": "__1e999__", "exact": "__0.1000000000000000055511151231257827__"}


def integers_written_as_decimals(m):
    """The same integers as the summary, spelled with fractions and exponents: the text is the summary's."""
    sheet = m["sheets"]["overview"]
    sheet["layout"].update(columns="__2.0__", rows="__1e0__", tile_width="__16E1__", gap="__20e-1__")
    sheet["layout"]["background"][2] = "__96.000__"
    sheet["tiles"][1]["cell"] = "__0.1e1__"
    sheet["tiles"][1]["content_rect"][2] = "__1.6e+2__"
    sheet["selection"]["tile_budget"] = "__2.00__"
    m["streams"]["video"]["locator"]["index"] = "__-0.0__"


def linked_with_local_assets(m):  # linked mode allows a source to be elsewhere; it does not require it
    m["source_mode"] = "linked"


def two_records_one_path(m):  # both describe the same bytes
    m["assets"]["first-again"] = deepcopy(m["assets"]["first-image"])


def audio_ranges_from_one_index(m):  # two observations, as long as they agree on where the index is
    _second_range(m, "0", ZERO)


def preview_derived_from_an_image(m):  # an image stream's preview may be a derivative of its asset
    _still(m)
    m["processes"]["shrink"] = {"name": "resize", "version": "1", "inputs": ["first-image"], "parameters": {}}
    m["assets"]["small"] = {**deepcopy(m["assets"]["first-image"]), "process": "shrink",
                            "location": {"path": "images/small.png"}}
    m["samples"]["still"]["image"] = "small"


def audio_range_of_unknown_time(m):  # nothing to compare with the known time of the other range
    _second_range(m, "0", ZERO)
    m["samples"]["tone-half"].update(time=None, time_basis="unknown", time_map=None, uncertainty=None)


def data_stream_with_records(m):
    _records(m, "0", "1")


def audio_times_not_in_index_order(m):  # the order rule is about frames
    m["samples"]["earlier"] = {
        "stream": "audio", "native": {"kind": "audio", "epoch": "0", "index": "24000", "count": "100", "pts": None},
        "time": {"n": "-1", "d": "1"}, "time_basis": "provided", "time_map": None, "uncertainty": None,
        "process": "index"}


def path_through_another_path(m):  # not a matter for the semantic level; no such file can exist
    m["assets"]["nested"] = {**deepcopy(m["assets"]["first-image"]),
                             "location": {"path": "images/frame-1.png/inner.png"}}


def two_sheets_one_coverage_record(m):  # shared, since both show the same frames
    m["sheets"]["again"] = deepcopy(m["sheets"]["overview"])


def extension_payload_in_a_record(m):  # any extensions map will do, not only the root's
    m["samples"]["first"]["extensions"] = {"org.example.test.v1": {"axis": "alternate"}}
    m["required_extensions"] = ["org.example.test.v1"]


def unsupported_extension_and_an_error(m):  # the extension may change the rule, so the error is not reported
    unsupported_extension(m)
    m["coverage"]["video-preview"]["max_selected_gap"] = dict(HALF)


def awkward_text(m):
    """Strings that test how the text projection writes free text."""
    m["samples"]["first"]["issues"] = [
        {"code": "timestamp_estimated", "detail": 'Quoted "text", a back\\slash and\na newline.'}]
    m["sheets"]["overview"]["issues"].append(
        {"code": "note", "detail": "tab\there, bell\u0007, delete\u007f, caf\u00e9, line\u2028separator, \U0001f3ac",
         "interval": {"start": dict(ZERO), "end": dict(HALF)}})
    m["time_maps"]["video-time"]["uncertainty"] = None
    for name in ("first", "last"):
        m["samples"][name]["uncertainty"] = None


# (name, example manifest it starts from, edit or None)
VALID = [
    ("minimal", "minimal", None), ("summary", "summary", None), ("linked", "linked", None),
    ("large-times", "summary", large_times),
    ("repeated-time-in-order", "summary", _same_time),
    ("unknown-time-without-sheets", "summary", unknown_time_without_sheets),
    ("unmeasured-uncertainty", "summary", unmeasured_uncertainty),
    ("optional-extension", "summary", optional_extension),
    ("open-annotation-data", "summary", open_annotation_data),
    ("audio-only", "minimal", audio_only),
    ("image-only", "summary", image_only),
    ("awkward-text", "summary", awkward_text),
    ("number-beyond-binary64", "summary", number_beyond_binary64),
    ("integers-written-as-decimals", "summary", integers_written_as_decimals),
    ("linked-with-local-assets", "summary", linked_with_local_assets),
    ("two-records-one-path", "summary", two_records_one_path),
    ("audio-ranges-from-one-index", "summary", audio_ranges_from_one_index),
    ("preview-derived-from-an-image", "summary", preview_derived_from_an_image),
    ("audio-range-of-unknown-time", "summary", audio_range_of_unknown_time),
    ("data-stream-with-records", "summary", data_stream_with_records),
    ("audio-times-not-in-index-order", "summary", audio_times_not_in_index_order),
    ("path-through-another-path", "summary", path_through_another_path),
    ("two-sheets-one-coverage-record", "summary", two_sheets_one_coverage_record),
]

# valid cases whose edit leaves "__literal__" strings for `unquoted` to turn into numbers
RAW = {"number-beyond-binary64", "integers-written-as-decimals"}

# edits of the summary that need the extension org.example.test.v1: unsupported, not invalid
UNSUPPORTED = [unsupported_extension, extension_payload_in_a_record, unsupported_extension_and_an_error]


def unquoted(data: bytes) -> bytes:
    """Replace each JSON string "__X__" by the bare text X, for a number that Python would not keep as written."""
    return re.sub(rb'"__([^"]*)__"', rb"\1", data)



# (name, bytes, expected error code): not manifests, only what a strict JSON reader must refuse
JSON = [
    ("duplicate_key", b'{"a":1,"a":2}', "duplicate_key"),
    ("duplicate_key", b'{"nested":{"a":1,"a":2}}', "duplicate_key"),
    ("nonfinite_number", b'{"value":NaN}', "nonfinite_number"),
    ("nonfinite_number", b'{"value":Infinity}', "nonfinite_number"),
    ("invalid_unicode", b'{"value":"\\ud800"}', "invalid_unicode"),
    ("byte_order_mark", b'\xef\xbb\xbf{}', "byte_order_mark"),
    ("nonfinite_number", b'{"value":-Infinity}', "nonfinite_number"),
    ("invalid_unicode", b'{"value":"\xff"}', "invalid_unicode"),              # not UTF-8
    ("invalid_unicode", b'{"value":"\xed\xa0\x80"}', "invalid_unicode"),      # a surrogate written directly
    ("invalid_unicode", b'{"value":"\\udc00\\ud800"}', "invalid_unicode"),     # a pair the wrong way round
    ("invalid_unicode", b'{"\\ud800":1}', "invalid_unicode"),                  # in a key
    ("json_syntax", b'{"value":1,}', "json_syntax"),
    ("json_syntax", b'{"value":01}', "json_syntax"),
    ("json_syntax", b'{"value":"a\tb"}', "json_syntax"),                       # a raw control character
    ("json_syntax", b'{} {}', "json_syntax"),
    ("json_syntax", b'', "json_syntax"),
    ("duplicate_key", b'{"a":1,"\\u0061":2}', "duplicate_key"),                # one key, spelled two ways
]

# (bytes, what it is): well-formed JSON that is not an object, which the schema level refuses
FILES = [(b"[]\n", "an array"), (b"null\n", "null"), (b'"ROAMV"\n', "a string")]

# valid cases whose sheet text is published beside them
TEXT = ("summary", "awkward-text", "repeated-time-in-order", "large-times", "integers-written-as-decimals")
