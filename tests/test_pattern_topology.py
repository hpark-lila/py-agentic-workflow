from pattern_topology import _assert_topology


# -------------------------- Pattern Topology Tests -------------------------- #
def test_classify_and_act_routes_to_one_specialist_path():
    _assert_topology("01_classify_and_act", "examples/01_classify_and_act.paw")


def test_fanout_and_synthesize_uses_parallel_workers_then_synthesis():
    _assert_topology("02_fanout_and_synthesize", "examples/02_fanout_and_synthesize.paw")


def test_adversarial_verification_feedback_controls_repair():
    _assert_topology("03_adversarial_verification", "examples/03_adversarial_verification.paw")


def test_generate_and_filter_uses_multiple_generators_then_filter():
    _assert_topology("04_generate_and_filter", "examples/04_generate_and_filter.paw")


def test_tournament_uses_attempts_pairwise_judges_and_final_judge():
    _assert_topology("05_tournament", "examples/05_tournament.paw")


def test_loop_until_done_has_bounded_stop_condition():
    _assert_topology("06_loop_until_done", "examples/06_loop_until_done.paw")
