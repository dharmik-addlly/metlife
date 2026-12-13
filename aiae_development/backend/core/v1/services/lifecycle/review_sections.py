"""Map lifecycle approval artifacts to their workspace sections.

The approval inbox and notifications share these titles and relative routes
so both take the reviewer to the same artifact section.
"""

REVIEW_SECTIONS = {
    "context_package": ("Context review", "context/package"),
    "requirement_baseline": ("Business requirements", "requirements/review"),
    "data_mapping_feasibility": ("Field mapping", "data/mapping"),
    "data_flow_design": ("Data flow", "data/flow"),
    "entity_relationship_design": ("ER diagram", "data/model"),
    "architecture_design": ("Architecture", "design/architecture"),
    "test_case_baseline": ("Test cases", "cases/cases"),
    "html_prototype": ("Interactive prototype", "interactive-prototype/prototype"),
    "synthetic_dataset": ("Synthetic test data", "synthetic-data/data"),
    "implementation_plan": ("Implementation plan", "plan/plan"),
    "build_candidate": ("Code build", "build/tasks"),
    "final_test_report": ("Application testing", "test/final"),
}
