import { buildProgress } from "../Build/buildProgress";
import { testingState, testingPercent } from "./testingState";

export const testStagePercentFrom = (state, build) => testingPercent(state, build);
export const testStagePercent = (systemId) => testingPercent(testingState.read(systemId), buildProgress.read(systemId));
