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
    }
  }

  onTestSuiteResult(suite) {
    this.#said(suite.errors());
  }
  onTestModuleEnd(file) {
    this.#said(file.errors());
  }

  onTestRunEnd(_files, unhandled) {
    this.#said(unhandled);
    console.log(`${this.passed} passed, ${this.failed} failed`);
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
