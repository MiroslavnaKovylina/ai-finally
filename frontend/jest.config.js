const nextJest = require("next/jest");

// next/jest wires SWC transforms, CSS/asset mocks, and tsconfig path aliases
// from the existing Next app, so tests transform exactly like the app build.
const createJestConfig = nextJest({ dir: "./" });

/** @type {import('jest').Config} */
const config = {
  testEnvironment: "jest-environment-jsdom",
  setupFilesAfterEnv: ["<rootDir>/jest.setup.js"],
  moduleNameMapper: {
    "^@/(.*)$": "<rootDir>/src/$1",
  },
};

module.exports = createJestConfig(config);
