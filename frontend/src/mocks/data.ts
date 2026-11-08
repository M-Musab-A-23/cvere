// Sample data for screens that have no endpoint yet. Every export here is only read when
// USE_MOCKS is on. Keep this file the single list of what is mocked:
//
//   - careersStats.averageDecisionDays: "average decision time" on the Careers header. There is
//     no endpoint that reports it.

export const careersStats = {
  averageDecisionDays: 7,
} as const;
