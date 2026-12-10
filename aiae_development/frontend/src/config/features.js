/**
 * Feature flags.
 *
 * AZURE_BOARDS_ENABLED: Azure Boards is not part of the project for now. While
 * this is false every way into it is cut: the workspace "Azure Boards" nav item,
 * the per-system "Azure Boards" sidebar section, the /boards and
 * /systems/:id/azure/* routes (they redirect away), the board project switcher
 * behaviour and the work item links. The Azure Boards UI itself
 * (src/Components/AzureBoards) is kept intact so it can be switched back on by
 * setting this to true.
 */
export const AZURE_BOARDS_ENABLED = false;

// Hidden until the monitoring workflow has been agreed.
export const MONITORING_ENABLED = false;
