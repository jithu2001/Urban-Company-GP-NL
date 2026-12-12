import '@testing-library/jest-dom/vitest';

beforeEach(() => {
  if (typeof localStorage === 'undefined') return; // node-environment tests (server)
  localStorage.clear();
  sessionStorage.clear();
});
