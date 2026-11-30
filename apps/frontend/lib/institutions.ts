// Establishments of the NAU group as listed on https://nau.tn/nau-group/ (checked 27 November 2026).
// 2I2S (2i2s.tn) presents itself as a NAU school, but neither nau.tn nor iit.tn/groupe-nau list it
// and its contact details are placeholders, so it is left out until the group confirms it.
// Names and summaries are translated in lib/i18n; programs and conditions come from the API.

export type InstitutionCode = "IIT" | "ISB" | "ISA" | "NAUE"

export type Institution = {
  code: InstitutionCode
  /** Short label shown on badges and filters. */
  label: string
  logo: string
  /** Official photo from the school's website, when one is available. */
  photo?: string
  website: string
}

export const INSTITUTIONS: Institution[] = [
  {
    code: "IIT",
    label: "IIT",
    logo: "/brand/logos/iit.png",
    photo: "/brand/iit-ai-hub.webp",
    website: "https://iit.tn/",
  },
  {
    code: "ISB",
    label: "ISB",
    logo: "/brand/logos/isb.png",
    photo: "/brand/isb-campus.webp",
    website: "https://isb.tn/",
  },
  {
    code: "ISA",
    label: "ISA",
    logo: "/brand/logos/isa.png",
    website: "https://isa.tn/",
  },
  {
    code: "NAUE",
    label: "NAU Executive",
    logo: "/brand/logos/nau-executive.png",
    website: "https://nauexecutive.com/",
  },
]

/** Sources of the recognitions in messages.highlights.items, in the same order. */
export const HIGHLIGHT_SOURCES = [
  "https://iit.tn/a-propos/accreditations/",
  "https://isb.tn/isb/",
  "https://isa.tn/",
]

export const GROUP = {
  name: "North American Private University Co.",
  website: "https://nau.tn/",
  phone: "+216 74 46 50 20",
  email: "info@nau.tn",
}

// Group accounts linked from the footer of nau.tn (checked 27 November 2026).
export const SOCIAL_LINKS = [
  { network: "Facebook", url: "https://www.facebook.com/isbiit" },
  { network: "Instagram", url: "https://www.instagram.com/iit_isb/" },
  { network: "X", url: "https://x.com/NorthTunisie" },
] as const
