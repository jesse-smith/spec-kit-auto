"""T013: Unit tests for tasks.md parser."""


from speckit_auto.tasks_parser import parse_tasks_file

SAMPLE_TASKS_MD = """\
# Tasks: Test Feature

## Phase 1: Setup

- [X] T001 Create directory structure
- [ ] T002 Create pyproject.toml

## Phase 2: Core

- [ ] T003 [P] Implement module A
- [ ] T004 [P] Implement module B
- [ ] T005 Integrate A and B (depends: T003, T004)
"""


class TestParseTasksFile:
    """Test tasks.md parsing."""

    def test_extracts_phases(self):
        phases = parse_tasks_file(SAMPLE_TASKS_MD)
        assert len(phases) == 2
        assert phases[0].name == "Phase 1: Setup"
        assert phases[1].name == "Phase 2: Core"

    def test_extracts_tasks_per_phase(self):
        phases = parse_tasks_file(SAMPLE_TASKS_MD)
        assert len(phases[0].tasks) == 2
        assert len(phases[1].tasks) == 3

    def test_task_id_extraction(self):
        phases = parse_tasks_file(SAMPLE_TASKS_MD)
        ids = [t.id for t in phases[0].tasks]
        assert ids == ["T001", "T002"]

    def test_task_completed_flag(self):
        phases = parse_tasks_file(SAMPLE_TASKS_MD)
        assert phases[0].tasks[0].completed is True
        assert phases[0].tasks[1].completed is False

    def test_task_parallel_flag(self):
        phases = parse_tasks_file(SAMPLE_TASKS_MD)
        assert phases[1].tasks[0].parallel is True
        assert phases[1].tasks[1].parallel is True
        assert phases[1].tasks[2].parallel is False

    def test_task_description(self):
        phases = parse_tasks_file(SAMPLE_TASKS_MD)
        assert "Create directory structure" in phases[0].tasks[0].description

    def test_empty_file(self):
        phases = parse_tasks_file("")
        assert phases == []

    def test_malformed_headings(self):
        content = "## Not a phase heading\n- [ ] T001 Some task\n"
        phases = parse_tasks_file(content)
        # Should still find the heading but no phase number
        assert len(phases) == 1

    def test_missing_task_ids(self):
        content = "## Phase 1: Test\n- [ ] No ID here\n"
        phases = parse_tasks_file(content)
        assert len(phases) == 1
        assert phases[0].tasks[0].id is None

    def test_phase_number_extraction(self):
        phases = parse_tasks_file(SAMPLE_TASKS_MD)
        assert phases[0].number == 1
        assert phases[1].number == 2
