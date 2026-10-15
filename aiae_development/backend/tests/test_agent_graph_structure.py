import unittest

from core.v1.services.agents.graph import AgentGraphManager as PublicGraphManager
from core.v1.services.agents.graph_definition import build_graph
from core.v1.services.agents.graph_execution import AgentGraphExecution, AgentGraphRun
from core.v1.services.agents.graph_manager import AgentGraphManager
from core.v1.services.agents.graph_resume import prepare_answers_resume
from core.v1.services.agents.graph_validation import graph_config


class AgentGraphStructureTests(unittest.TestCase):
    def test_graph_facade_keeps_the_manager_interface_stable(self) -> None:
        self.assertIs(PublicGraphManager, AgentGraphManager)
        self.assertTrue(issubclass(AgentGraphManager, AgentGraphExecution))
        self.assertTrue(callable(build_graph))
        self.assertTrue(callable(prepare_answers_resume))
        self.assertTrue(callable(graph_config))
        self.assertTrue(hasattr(AgentGraphRun, "__dataclass_fields__"))


if __name__ == "__main__":
    unittest.main()
