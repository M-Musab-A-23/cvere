// The one switch for data that has no backend endpoint yet. When it is off (the default) the pages
// show only what the API returns and hide anything that would need invented numbers. Turn it on
// with VITE_USE_MOCKS=true to see those parts filled with typed sample data from ./data.ts.
export const USE_MOCKS = import.meta.env.VITE_USE_MOCKS === "true";
