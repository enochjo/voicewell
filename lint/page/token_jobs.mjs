const JOBS = {
  corner: /^--(?:round|[\w-]+-r(?:-[a-z]+)?)$/,
  text: /^--text-/,
  height: /^--line(?:-|$)/,
  weight: /^--weight-/,
  letters: /-letter-spacing$/,
  layer: /^--layer-/,
  font: /^--font-/,
};

export const jobsOf = (token) => Object.keys(JOBS).filter((job) => JOBS[job].test(token));
