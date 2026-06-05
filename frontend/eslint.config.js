import js from "@eslint/js";
import react from "eslint-plugin-react";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import globals from "globals";

// Flat config (ESLint 9+), matching Vite's official React template setup.
//
// react-hooks's own "recommended" preset (v7+) pulls in its full
// React-Compiler-readiness ruleset (immutability, purity, etc.), which is
// tuned for code already opting into the compiler. This project isn't, so
// only the two rules that are the actual point of hooks linting are taken
// directly off the plugin instead of the whole preset.
export default [
  { ignores: ["dist/**", "node_modules/**"] },
  js.configs.recommended,
  react.configs.flat.recommended,
  react.configs.flat["jsx-runtime"], // React 17+ automatic JSX runtime - no `import React` needed per file
  {
    files: ["**/*.{js,jsx}"],
    plugins: {
      "react-hooks": reactHooks,
      "react-refresh": reactRefresh,
    },
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "module",
      globals: globals.browser,
    },
    settings: {
      react: { version: "detect" },
    },
    rules: {
      "react-hooks/rules-of-hooks": "error",
      "react-hooks/exhaustive-deps": "warn",
      "react-refresh/only-export-components": ["warn", { allowConstantExport: true }],
      "no-unused-vars": ["warn", { argsIgnorePattern: "^_" }],
      // This project doesn't use the `prop-types` package (and isn't
      // TypeScript), so react/recommended's prop-types rule has nothing
      // valid to check against - it would just flag every component prop.
      "react/prop-types": "off",
    },
  },
];
