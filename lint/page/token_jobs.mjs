export const JOBS = [
  {
    job: "a corner",
    token: /^--(?:round|[\w-]+-r(?:-[a-z]+)?)$/,
    property: /^(?:-\w+-)?border(?:-\w+)*-radius$/,
    named: "--...-r",
  },
  { job: "a size of text", token: /^--text-/, property: /^font(?:-size)?$/, named: "--text-..." },
  { job: "a height of line", token: /^--line(?:-|$)/, property: /^(?:font|line-height)$/, named: "--line-..." },
  { job: "a weight of text", token: /^--weight-/, property: /^font(?:-weight)?$/, named: "--weight-..." },
  {
    job: "a space between letters",
    token: /-letter-spacing$/,
    property: /^letter-spacing$/,
    named: "--...-letter-spacing",
  },
  { job: "a layer", token: /^--layer-/, property: /^z-index$/, named: "--layer-..." },
  { job: "a font", token: /^--font-/, property: /^font(?:-family)?$/, named: "--font-..." },
];

export const jobsOf = (token) => JOBS.filter(({ token: named }) => named.test(token));
