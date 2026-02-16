"""T005: Unit tests for PhaseID enum ordering, WorkflowStatus enum, and PhaseDefinition."""



class TestPhaseID:
    """Test PhaseID enum ordering and membership."""

    def test_phase_ordering(self):
        """Phases must be ordered: SPECIFY < CLARIFY < PLAN < ... < COMPLETE."""
        from speckit_auto.phases import PhaseID

        ordered = list(PhaseID)
        expected = [
            PhaseID.SPECIFY,
            PhaseID.CLARIFY,
            PhaseID.PLAN,
            PhaseID.TASKS,
            PhaseID.ANALYZE,
            PhaseID.IMPLEMENT,
            PhaseID.PR,
            PhaseID.CI,
            PhaseID.COMPLETE,
        ]
        assert ordered == expected

    def test_phase_count(self):
        """There must be exactly 9 phases."""
        from speckit_auto.phases import PhaseID

        assert len(PhaseID) == 9

    def test_phase_values_are_strings(self):
        """Phase values should be their uppercase string names."""
        from speckit_auto.phases import PhaseID

        for phase in PhaseID:
            assert phase.value == phase.name

    def test_phase_next(self):
        """Each phase (except COMPLETE) should have a next phase."""
        from speckit_auto.phases import PhaseID

        phases = list(PhaseID)
        for i, phase in enumerate(phases[:-1]):
            assert phase.next() == phases[i + 1]

    def test_phase_next_complete_returns_none(self):
        """COMPLETE.next() should return None."""
        from speckit_auto.phases import PhaseID

        assert PhaseID.COMPLETE.next() is None


class TestWorkflowStatus:
    """Test WorkflowStatus enum."""

    def test_all_statuses_exist(self):
        """Must have pending, running, paused, error, completed, skipped."""
        from speckit_auto.phases import WorkflowStatus

        expected = {"pending", "running", "paused", "error", "completed", "skipped"}
        actual = {s.value for s in WorkflowStatus}
        assert actual == expected

    def test_is_resumable(self):
        """Only paused and error are resumable."""
        from speckit_auto.phases import WorkflowStatus

        assert WorkflowStatus.PAUSED.is_resumable
        assert WorkflowStatus.ERROR.is_resumable
        assert not WorkflowStatus.RUNNING.is_resumable
        assert not WorkflowStatus.COMPLETED.is_resumable
        assert not WorkflowStatus.PENDING.is_resumable

    def test_is_skippable(self):
        """Only paused and error are skippable."""
        from speckit_auto.phases import WorkflowStatus

        assert WorkflowStatus.PAUSED.is_skippable
        assert WorkflowStatus.ERROR.is_skippable
        assert not WorkflowStatus.RUNNING.is_skippable
        assert not WorkflowStatus.COMPLETED.is_skippable


class TestPhaseDefinition:
    """Test PhaseDefinition and phase group membership."""

    def test_all_phases_have_definitions(self):
        """Every PhaseID must have a corresponding PhaseDefinition."""
        from speckit_auto.phases import PHASE_DEFINITIONS, PhaseID

        for phase in PhaseID:
            assert phase in PHASE_DEFINITIONS, f"Missing definition for {phase}"

    def test_phase_groups(self):
        """Verify phase group assignments per data-model.md."""
        from speckit_auto.phases import PHASE_DEFINITIONS, PhaseID

        assert PHASE_DEFINITIONS[PhaseID.SPECIFY].group == 1
        assert PHASE_DEFINITIONS[PhaseID.CLARIFY].group == 2
        assert PHASE_DEFINITIONS[PhaseID.PLAN].group == 3
        assert PHASE_DEFINITIONS[PhaseID.TASKS].group == 3
        assert PHASE_DEFINITIONS[PhaseID.ANALYZE].group == 4

    def test_quality_gate_phases(self):
        """SPECIFY, PLAN, and TASKS should have quality gates."""
        from speckit_auto.phases import PHASE_DEFINITIONS, PhaseID

        assert PHASE_DEFINITIONS[PhaseID.SPECIFY].has_quality_gate
        assert PHASE_DEFINITIONS[PhaseID.PLAN].has_quality_gate
        assert PHASE_DEFINITIONS[PhaseID.TASKS].has_quality_gate
        assert not PHASE_DEFINITIONS[PhaseID.CLARIFY].has_quality_gate
        assert not PHASE_DEFINITIONS[PhaseID.CI].has_quality_gate

    def test_commit_artifact_phases(self):
        """Most phases should commit artifacts."""
        from speckit_auto.phases import PHASE_DEFINITIONS, PhaseID

        assert PHASE_DEFINITIONS[PhaseID.SPECIFY].commits_artifacts
        assert PHASE_DEFINITIONS[PhaseID.PLAN].commits_artifacts
        assert PHASE_DEFINITIONS[PhaseID.IMPLEMENT].commits_artifacts

    def test_prompt_templates_non_empty(self):
        """Every phase definition must have a non-empty prompt template."""
        from speckit_auto.phases import PHASE_DEFINITIONS

        for phase_id, defn in PHASE_DEFINITIONS.items():
            assert defn.prompt_template, f"Empty prompt for {phase_id}"
