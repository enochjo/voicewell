import { JOBS } from "../page/token_jobs.mjs";

const SPACES =
  /^--(?:space-[a-z]+|seam|start-up-lap|[\w-]+-(?:gap|in|in-[a-z]+|apart|room)|page-(?:top|right|bottom|left)|place-bottom)$/;
const WHERE =
  /^(?:top|right|bottom|left|inset(?:-\w+)*|transform|transform-origin|translate|vertical-align|(?:mask|background)-position)$/;
const AROUND = /^(?:(?:scroll-)?(?:margin|padding)(?:-\w+)*|(?:row-|column-)?gap)$/;
const HOW_BIG =
  /^(?:(?:min-|max-)?(?:width|height|inline-size|block-size)|flex|flex-basis|grid-(?:template|auto)(?:-\w+)?|(?:mask|background)-size|stroke-width)$/;

const COLOURS = [
  {
    job: "a colour of text",
    token: /^--(?:ink|dim|mic-on|on-[a-z]+|speaker-(?:\d+|ink)|[\w-]+-text)$/,
    property: /^(?:color|caret-color|text-decoration-color|-webkit-text-fill-color)$/,
    named: "--...-text",
  },
  {
    job: "a colour behind something",
    token:
      /^--(?:page|page-dimmed|bubble|panel|pill|surface|track|disabled|bar-rest|accent|accent-wash|danger|switch-on|tab|veil|qr-ink|separator|corrected-glow|speaker-ink|ink-spent|inked|speaker-tint|[\w-]+-(?:fill|cut))$/,
    property: /^(?:background|background-color|background-image|fill|stop-color)$/,
    named: "--...-fill",
  },
  {
    job: "a line drawn",
    token: /^--(?:outline-ink|field-line(?:-typing)?|[\w-]+-stroke)$/,
    property:
      /^(?:stroke|border(?:-(?:top|right|bottom|left|block|inline)(?:-(?:start|end))?)?(?:-color)?|outline(?:-color)?)$/,
    named: "--...-stroke",
  },
];

const OTHERS = [
  {
    job: "how see-through something is",
    token: /^--(?:shown|pressed|over-dim)$/,
    property: /^opacity$/,
    named: "--...-dim",
  },
  {
    job: "a shadow",
    token: /^--(?:[\w-]+-shadow|glow-spread|corrected-glow)$/,
    property: /^(?:box-shadow|text-shadow|filter|backdrop-filter)$/,
    named: "--...-shadow",
  },
  { job: "a space", token: SPACES, property: AROUND, named: "--...-gap" },
];

const LOOKS = [...JOBS, ...COLOURS, ...OTHERS];

const SIZE = { job: "a size", property: HOW_BIG, named: "one that isn't a space's or a colour's" };
const PLACE = { job: "a place", property: WHERE, named: "a space or a size" };

const jobsNamed = (token) => LOOKS.filter(({ token: named }) => named.test(token));

const jobsOfToken = (token) => {
  const jobs = jobsNamed(token);
  return jobs.length > 0 ? jobs : [SIZE];
};

const isASpace = (job) => job.token === SPACES;

function jobsWanted(property) {
  if (property.startsWith("--")) {
    return jobsOfToken(property);
  }
  return [...LOOKS, SIZE, PLACE].filter(({ property: wanted }) => wanted.test(property));
}

function fits(job, wanted, isWorkedOut) {
  if (wanted === job) {
    return true;
  }
  const isALength = job === SIZE || isASpace(job);
  return isALength && (wanted === PLACE || (isWorkedOut && (wanted === SIZE || isASpace(wanted))));
}

export function wrongIn({ property, value }, token) {
  const wanted = jobsWanted(property);
  const jobs = jobsOfToken(token);
  const isWorkedOut = /\b(?:calc|min|max|clamp|minmax)\(/.test(value);
  if (wanted.length === 0 || jobs.some((job) => wanted.some((each) => fits(job, each, isWorkedOut)))) {
    return null;
  }
  return `${token} is the token of ${jobs[0].job}, and ${property} takes ${wanted[0].job}, whose token's name says so: ${wanted[0].named}. Name one for this in phone_page/page/src/look/tokens.css, defined from ${token} if the two must agree`;
}
