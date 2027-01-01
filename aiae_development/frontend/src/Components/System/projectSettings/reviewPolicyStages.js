export const reviewGroups = [
  ["Requirements", [["context", "Context review"], ["requirements", "Business requirements"]]],
  ["Design", [["data_mapping", "Field mapping"], ["data_flow", "Data flow"], ["data_model", "ER diagram"], ["architecture", "Architecture"]]],
  ["Validation", [["test_cases", "Test cases"], ["prototype", "Interactive prototype"], ["synthetic_data", "Synthetic test data"]]],
  ["Build", [["implementation_planning", "Implementation plan"], ["build", "Code build"]]],
  ["Handover", [["final_tests", "Application testing"]]],
];

export const reviewStages = reviewGroups.flatMap(([, stages]) => stages);

