// Vitest's reporter for check_runs.py, beside it: says each failure in full as it happens, each test as it passes
// where that program sets VOICEWELL_SAYS_EACH_PASS, and what the tests print, then how many tests passed.

const SAYS_EACH_PASS = process.env.VOICEWELL_SAYS_EACH_PASS !== undefined;

export default class Progress {
  onInit(vitest) {
    this.vitest = vitest;
    this.passed = 0;
    this.failed = 0;
  }

  onUserConsoleLog({ content }) {
    process.stdout.write(content);
  }

  onTestCaseResult(test) {
    const { state, errors } = test.result();
    if (state === "skipped") {
      return;
    }
    this[state]++;
    if (state === "failed") {
      console.log(`FAILED  ${test.module.relativeModuleId} > ${test.fullName}`);
      this.#said(errors);
    } else if (SAYS_EACH_PASS) {
      console.log(`passed  ${test.name}`);
    }
  }

  // A file, or a group of tests, that failed outside any test.
  onTestSuiteResult(suite) {
    this.#said(suite.errors());
  }
  onTestModuleEnd(file) {
    this.#said(file.errors());
  }

  onTestRunEnd(_files, unhandled) {
    this.#said(unhandled);
    console.log(`${this.passed} passed, ${this.failed} failed`);
    // As pytest does, so a run that tested nothing never counts as a pass.
    if (this.passed + this.failed === 0) {
      process.exitCode = 1;
    }
  }

  #said(errors) {
    for (const error of errors) {
      this.vitest.logger.printError(error);
    }
  }
}
