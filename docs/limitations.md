# Limitations and method notes

- **Elapsed time is not effort.** Extra case-hours are time between logged completions. FLOWMIND methodology (not a cited finding): they are not converted to labour hours or money without resource-effort data.
- **Cohorts differ.** Affected and unaffected cases may differ in ways other than the loop. The cohort check only covers attributes present in the log (FLOWMIND methodology).
- **Simulation is optimistic by default.** The policy model changes one wait and holds everything else fixed; no queue interaction. See van der Aalst, "Business Process Simulation Survival Guide", Handbook on BPM 1, 2015, doi:10.1007/978-3-642-45100-3_15. The bootstrap interval covers case sampling only.
- **Event-log quality.** Missing, imprecise or coarse timestamps bias results: Bose, Mans, van der Aalst, IEEE CIDM 2013, doi:10.1109/cidm.2013.6597227; Suriadi et al., Information Systems 64 (2017), doi:10.1016/j.is.2016.07.011; Process Mining Manifesto, LNBIP 99 (2012), doi:10.1007/978-3-642-28108-2_19. These were identified by title and DOI; exact wording was not re-read.
- **Ties.** Same-timestamp events with no sequence column are quarantined until a reviewer records the order; Celonis documents the same ambiguity (https://docs.celonis.com/en/activity-table-sorting.html).
- **A missing event is not a missing step.** "required_step_not_logged" describes the log only.
