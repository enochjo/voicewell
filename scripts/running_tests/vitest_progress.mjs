import { appendFileSync } from "node:fs";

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
    this[state] += 1;
    const name = `${test.module.relativeModuleId} > ${test.fullName}`;
    this.#told(name, state, errors);
    if (state === "failed") {
      console.log(`FAILED  ${name}`);
      this.#said(errors);
    }
  }

  onTestSuiteResult(suite) {
    this.#toldOutsideATest(`${suite.module.relativeModuleId} > ${suite.fullName}`, suite.state(), suite.errors());
  }

  onTestModuleEnd(file) {
    this.#toldOutsideATest(file.relativeModuleId, file.state(), file.errors());
  }

  onTestRunEnd(files, unhandled) {
    for (const file of unhandled.length > 0 ? files : []) {
      this.#told(file.relativeModuleId, "failed", unhandled);
    }
    this.#said(unhandled);
    console.log(`${this.passed} passed, ${this.failed} failed`);
    if (this.passed + this.failed === 0) {
      process.exitCode = 1;
    }
  }

  #toldOutsideATest(name, state, errors) {
    if (errors.length > 0) {
      this.#told(name, "failed", errors);
    } else if (state === "passed") {
      this.#told(name, state, errors);
    }
    this.#said(errors);
  }

  #told(name, state, errors) {
    const why = state === "failed" ? (errors[0]?.message.split("\n")[0] ?? "it didn't say") : null;
    appendFileSync(process.env.VOICEWELL_TEST_RESULTS, `${JSON.stringify({ test: name, why })}\n`);
  }

  #said(errors) {
    for (const error of errors) {
      this.vitest.logger.printError(error);
    }
  }
}
