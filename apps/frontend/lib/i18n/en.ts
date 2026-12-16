import type { Messages } from "./fr"

export const en: Messages = {
  meta: {
    title: "Orientation — NAU Group Sfax",
    description:
      "Choose your programme at IIT or ISB, schools of the NAU group in Sfax, with an orientation assistant grounded in official documents.",
  },
  brand: { tagline: "Orientation", home: "NAU Group orientation: home" },
  nav: {
    label: "Main navigation",
    home: "Home",
    programs: "Programmes",
    allPrograms: "All programmes",
    programsOf: "Programmes at ",
    institutions: "Institutions",
    allInstitutions: "All institutions",
    admission: "Admission",
    faq: "FAQ",
    assistant: "Assistant",
    openMenu: "Open menu",
    closeMenu: "Close menu",
  },
  prefs: {
    language: "Language",
    theme: "Theme",
    light: "Light",
    dark: "Dark",
    system: "System",
  },
  account: { signIn: "Sign in", mySpace: "My space", signOut: "Sign out" },
  hero: {
    badge: "Smart orientation assistant",
    titleLead: "Your academic orientation with ",
    titleAccent: "AI",
    text: "Programmes, admission requirements and pre-registration at the International Institute of Technology and the International School of Business, explained from official documents.",
    ctaChat: "Chat with the assistant",
    ctaPrograms: "Explore programmes",
    imageAlt: "The NAU campus building in Sfax, home to IIT and ISB",
    trust: [
      {
        title: "Official information",
        text: "Taken from the IIT and ISB websites",
      },
      { title: "Your language", text: "French, Tunisian or Arabizi" },
      { title: "Personal guidance", text: "Based on your bac and interests" },
    ],
  },
  group: {
    title: "The NAU group institutions",
    text: "North American Private University brings together four institutions in Sfax, on Route de Tunis km 10 and Route Mharza km 1.5.",
    website: "Official website",
    onPlatform: "Programmes on this platform",
    seePrograms: "See programmes",
    source: "List published on nau.tn",
  },
  institutions: {
    IIT: {
      name: "International Institute of Technology",
      summary:
        "Engineering school: preparatory cycle, bachelor's and master's degrees and engineering tracks, including computer and industrial engineering accredited by ASIIN.",
    },
    ISB: {
      name: "International School of Business",
      summary:
        "Business school approved by the Ministry of Higher Education, with business administration programmes accredited by IACBE.",
    },
    ISA: {
      name: "International School of Architecture",
      summary:
        "IIT's architecture department, offering an architecture degree approved by the Ministry of Higher Education.",
    },
    NAUE: {
      name: "NAU Executive Training Institute",
      summary:
        "Continuing education in technology, engineering, business, languages and soft skills, with Full Stack, DevOps and Data science programmes.",
    },
  },
  highlights: {
    title: "Accreditations",
    items: [
      "EURO-INF® label in computer engineering and EUR-ACE® label in industrial engineering, awarded to IIT by ASIIN.",
      "ISB business administration programmes accredited by IACBE.",
      "IIT architecture degree (ISA) approved by the Ministry of Higher Education.",
    ],
    source: "Source",
  },
  features: {
    title: "What you can do here",
    text: "One place to get informed, check your chances and follow your application up to the interview.",
    items: [
      {
        title: "Ask your questions",
        text: "An assistant that answers from the schools' official documents.",
        points: [
          "In French, Tunisian or Arabizi",
          "As a bubble on every page or full screen",
          "The same conversation wherever you are on the site",
        ],
        action: "Open the assistant",
      },
      {
        title: "Explore programmes",
        text: "The catalogue published by IIT and ISB, with entry requirements.",
        points: [
          "Filter by institution and degree type",
          "Search by name or field",
          "Every requirement links to its official source",
        ],
        action: "See programmes",
      },
      {
        title: "Check your eligibility",
        text: "Compare your baccalaureate with the published requirements.",
        points: [
          "Bac section and average",
          "Instant, explained answer",
          "The final decision belongs to the school",
        ],
        action: "Check",
      },
      {
        title: "Follow your application",
        text: "After pre-registration, your candidate space.",
        points: [
          "Account created with your consent during pre-registration",
          "Track your application and interview",
          "Secure sign-in with e-mail and password",
        ],
        action: "My space",
      },
    ],
  },
  programs: {
    title: "Programmes",
    text: "Requirements and fees shown are those published by each school. Open a programme sheet to see its curriculum, prerequisites, tuition fees and payment terms.",
    search: "Search programmes",
    searchPlaceholder: "Computer science, management, engineering…",
    institution: "Institution",
    type: "Degree type",
    all: "All",
    results: (count: number) =>
      count === 0
        ? "No programmes"
        : count === 1
          ? "1 programme"
          : `${count} programmes`,
    empty: "No programme matches these filters.",
    reset: "Clear filters",
    years: (count: number) => `${count} years`,
    details: "Admission requirements",
    hideDetails: "Hide requirements",
    sections: "Accepted baccalaureate sections",
    minAverage: (value: string) => `Minimum average: ${value}/20`,
    notPublished: "Admission requirements not published yet.",
    source: "Official source",
    verified: (date: string) => `checked on ${date}`,
    unavailable:
      "The catalogue is temporarily unavailable. See the official IIT and ISB websites, or try again in a few minutes.",
    sheet: "See the sheet, curriculum and fees",
    publishedIn:
      "Programme names and requirements are published in French by the schools.",
  },
  programSheet: {
    back: "All programmes",
    catalogueTitle: "Programme catalogue",
    catalogueText:
      "The programmes published by the schools of the NAU Group: curriculum, admission requirements, tuition fees and payment terms.",
    nav: "Sections of the sheet",
    overview: "Overview",
    careers: "Career outcomes",
    programme: "Curriculum",
    specialties: "Specialisations",
    subjects: "Subjects",
    year: (count: number) => `Year ${count}`,
    semester: (count: number) => `Semester ${count}`,
    credits: (value: string) => `${value} credits`,
    noSubjects: "The detailed curriculum is not published yet.",
    admission: "Admission and prerequisites",
    pathways: "Further studies",
    fees: "Tuition fees and payment terms",
    feeYear: (year: string) => `Academic year ${year}`,
    paymentTerms: "Payment terms",
    noFees:
      "The tuition fees of this programme are not published yet. Contact the school or ask the assistant.",
    feesNote:
      "Amounts published by the school: they may change from one year to the next.",
    apply: "Pre-register",
    askAssistant: "Ask the assistant",
    checkEligibility: "Check my eligibility",
    unavailable:
      "This sheet is temporarily unavailable. Try again in a few minutes.",
  },
  programTypes: {
    prepa: "Preparatory cycle",
    licence: "Bachelor's degree",
    ingenieur: "Engineering degree",
    mastere: "Master's degree",
    autre: "Other programme",
  },
  admission: {
    title: "Admission, from question to interview",
    steps: [
      {
        title: "Talk to the assistant",
        text: "Describe your baccalaureate and your interests.",
      },
      {
        title: "Compare programmes",
        text: "Duration, careers and requirements published by each school.",
      },
      {
        title: "Pre-register",
        text: "Your application is created with your consent, then reviewed by the academic team.",
      },
      {
        title: "Attend the interview",
        text: "The admission decision belongs to the school's manager.",
      },
    ],
  },
  eligibility: {
    section: "Baccalaureate section",
    average: "Average /20",
    averageHelp: "Overall bac average, between 0 and 20.",
    unavailable:
      "Eligibility checks will be available as soon as the catalogue responds.",
    bacSections: {
      Mathématiques: "Mathematics",
      "Sciences expérimentales": "Experimental sciences",
      "Sciences techniques": "Technical sciences",
      "Sciences de l'informatique": "Computer science",
      "Économie et gestion": "Economics and management",
      Lettres: "Arts",
      Sport: "Sport",
    },
  },
  wizard: {
    title: "Your orientation, step by step",
    text: "Describe your background: we suggest programmes from the official catalogue, then compare your bac with the requirements each school publishes.",
    steps: ["Level", "Diploma", "Interests", "Institution", "Results"],
    progress: (step: number, total: number) => `Step ${step} of ${total}`,
    back: "Back",
    next: "Continue",
    showResults: "See my recommendations",
    restart: "Start over",
    edit: "Edit",
    levelTitle: "Where are you in your studies?",
    levels: {
      bac: {
        title: "Baccalaureate",
        text: "Final year or bac holder: access to the preparatory cycle and bachelor's degrees.",
      },
      prepa: {
        title: "Preparatory cycle completed",
        text: "Preparatory cycle diploma (MP, PC or PT): access to the engineering cycle.",
      },
      licence: {
        title: "Bachelor's degree",
        text: "Bachelor's in one of the fields published by the school: access to the engineering cycle.",
      },
    },
    levelSource: "Based on the prerequisites published by the schools.",
    diplomaTitle: "Your baccalaureate",
    diplomaText:
      "Your section and average are only used to compare them with the published requirements.",
    averageUnknown: "I don't know my average yet",
    averageInvalid: "Enter an average between 0 and 20.",
    diploma: "Diploma obtained after the bac",
    diplomaPlaceholder: "E.g. bachelor's in business computing",
    goalLabel: "Your goal (optional)",
    goalPlaceholder: "E.g. become a software engineer, work in finance…",
    whyGoal: (goal: string) => `Your goal: ${goal}`,
    interestsTitle: "What are you interested in?",
    interestsText: "Choose one or more fields.",
    interests: {
      computing: "Computing and digital",
      engineering: "Engineering and technology",
      business: "Management and business",
      sciences: "Mathematics and sciences",
    },
    schoolTitle: "Do you prefer an institution?",
    anySchool: "No preference",
    resultsTitle: "Programmes recommended for you",
    resultsText:
      "Three separate answers for each programme: why it fits you, what the published requirements say, and who decides on admission.",
    noResults:
      "No catalogue programme matches this level and institution. Try without an institution preference, or ask the assistant.",
    whyTitle: "Why this programme",
    whyLevel: "Open after your level of studies",
    whyInterest: (interests: string) => `Matches your interests: ${interests}`,
    whySchool: "At the institution you chose",
    conditionsTitle: "Published requirements",
    decisionTitle: "Admission decision",
    decisionText:
      "Made by the school after reviewing your application and an interview. Nothing on this page is an admission.",
    status: {
      eligible: "Published requirements met",
      not_eligible: "Published requirements not met",
      to_check: "To be checked",
      insufficient: "Insufficient information",
      no_average: "Average needed",
      error: "Check unavailable",
    },
    statusText: {
      eligible: "Your section and average match every published requirement.",
      not_eligible: "At least one published requirement is not met.",
      to_check:
        "The published requirements do not allow a conclusion from your bac alone.",
      insufficient:
        "The school has not published admission requirements for this programme yet.",
      no_average:
        "Enter your average to compare it with the published requirements.",
      error:
        "The eligibility service is not responding. Try again in a moment.",
    },
    checks: {
      bac_section: {
        met: "Your section is among the accepted sections",
        unmet: "Your section is not among the accepted sections",
      },
      min_bac_average: {
        met: "Your average reaches the published minimum",
        unmet: "Your average is below the published minimum",
      },
    },
    unverified: {
      bac_section: "No list of sections is published.",
      min_bac_average:
        "No minimum average is published: your average is not compared with any threshold.",
      prerequisites:
        "Other requirements are published and must be reviewed by the school:",
    },
    nextTitle: "Next steps",
    nextChat: "Discuss these results with the assistant",
    nextSource: "Read the official requirements",
    nextSchool: "Contact the school",
    missingTitle: "Information to complete",
    missingText:
      "The more precise your profile, the better the recommendation.",
    complete: "Complete",
    missing: {
      average:
        "Your baccalaureate average is missing: eligibility cannot be checked.",
      diploma: "Give your degree to refine the recommendation.",
      goal: "Tell us your career goal.",
      prerequisites:
        "Some conditions (prerequisites) must be checked with the school.",
    },
    chatHint:
      "Your profile and these results are added to your message; you can edit it before sending.",
  },
  faq: {
    title: "Frequently asked questions",
    items: [
      {
        q: "Do I need an account to use the assistant?",
        a: "No. The assistant, the catalogue and the eligibility check are open to everyone. A candidate account is only created during pre-registration.",
      },
      {
        q: "Are the assistant's answers official?",
        a: "The assistant relies on documents published by IIT and ISB, but it can be wrong. Always confirm requirements and fees with the school: the admission decision is theirs.",
      },
      {
        q: "Where can I find tuition fees?",
        a: "They are not in the platform's catalogue yet. IIT publishes them on its “Procédure et frais d'inscription” page.",
        link: {
          label: "Registration procedure and fees (iit.tn)",
          href: "https://iit.tn/test/procedure-et-frais-dinscription/",
        },
      },
      {
        q: "How does pre-registration work?",
        a: "During the conversation, the assistant offers to create your application. It is only saved with your explicit consent, then reviewed by the academic team, who will offer you an interview.",
      },
      {
        q: "Which language can I write in?",
        a: "The assistant is designed for French, Tunisian dialect and Arabizi (Tunisian written in Latin letters).",
      },
    ],
  },
  footer: {
    description:
      "Orientation space for future students of the North American Private University group institutions in Sfax.",
    institutions: "Institutions",
    orientation: "Orientation",
    contact: "Group contact",
    social: "Group social media",
    address: [
      "Route de Tunis km 10, Technopole El Ons, Sfax",
      "Route Mharza km 1.5, Sfax",
    ],
    privacy: "Privacy and cookies",
    rights:
      "Institutional logos and content: North American Private University Co. and its institutions.",
  },
  chat: {
    title: "Orientation assistant",
    subtitle: "NAU Group, IIT and ISB",
    open: "Need help?",
    close: "Minimise",
    minimize: "Minimise the assistant",
    fullscreen: "Open full screen",
    greeting:
      "Hello! I'm the IIT and ISB orientation assistant. Ask your question in French, Tunisian or Arabizi.",
    suggestionsLabel: "Suggested questions",
    suggestions: [
      {
        label: "Admission requirements",
        question:
          "Quelles sont les conditions d'admission à l'IIT et à l'ISB ?",
      },
      {
        label: "Available programmes",
        question: "Quelles formations proposent l'IIT et l'ISB ?",
      },
      {
        label: "Tuition fees",
        question: "Quels sont les frais de scolarité ?",
      },
      {
        label: "Required documents",
        question: "Quels documents faut-il fournir pour la préinscription ?",
      },
    ],
    log: "Conversation with the assistant",
    input: "Your question",
    placeholder: "Type your question…",
    send: "Send",
    you: "You: ",
    assistant: "Assistant: ",
    typing: "The assistant is writing a reply",
    sources: "Official sources",
    source: "Source",
    now: "Now",
    emptyTitle: "Your guidance space",
    emptyText:
      "Ask your question below, or pick a topic in the quick suggestions.",
    keyboardHint: "Enter to send · Shift + Enter for a new line",
    navLabel: "Assistant navigation",
    newConversation: "New conversation",
    collapse: "Collapse the side panel",
    expand: "Open the side panel",
    history: "My conversations",
    current: "Current conversation",
    historyEmpty: "Your conversation will appear here.",
    quick: "Quick suggestions",
    openMenu: "Open the menu",
    closeMenu: "Close the menu",
    stop: "Stop the reply",
    searching: "Searching the official documents…",
    queued: "Your question is waiting in the queue…",
    writing: "Writing the reply…",
    verifying: "Checking the sources",
    noSource: "No official source",
    clarification: "Clarification needed",
    tools: {
      label: "Answer taken from",
      rechercher_formations: "Published catalogue",
      conditions_admission: "Published catalogue",
      frais_formation: "Published catalogue",
      rechercher_documents: "Official documents",
      orienter_candidat: "Orientation",
      preinscrire: "Pre-registration",
      reserver_entretien: "Interview appointment",
    },
    confirmation: {
      title: "Check before confirming",
      confirmed: "Confirmed",
      cancelled: "Cancelled: nothing was saved",
      expired: "Expired: ask the assistant again",
      remaining: (minutes: number, seconds: string) =>
        `Expires in ${minutes} min ${seconds} s`,
      action: "Action",
      actions: {
        soumettre: "Send your pre-registration",
        reserver: "Book this interview appointment",
      } as Record<string, string>,
      fields: {
        program_id: "Programme",
        first_name: "First name",
        last_name: "Last name",
        birth_date: "Date of birth",
        phone: "Phone",
        city: "City",
        bac_section: "Bac section",
        bac_average: "Bac average",
        bac_year: "Bac year",
        date: "Date",
        heure: "Time",
        lieu: "Place",
        formation: "Programme",
      } as Record<string, string>,
      notices: {
        soumettre:
          "Nothing is sent before your click. By confirming, you accept the processing of your data for your application. To correct, write for example “city: Sousse”.",
        reserver:
          "Nothing is booked before your click. Until then, the slot stays open to other candidates.",
      } as Record<string, string>,
      confirm: "Confirm",
      cancel: "Cancel",
      pending: "One moment…",
      savedNote: "Done: the assistant's answer follows below.",
      cancelledNote: "You can ask again at any time.",
      expiredNote:
        "The time limit has passed: the request is no longer valid. Nothing was saved.",
      cancelledReply: "All right, I saved nothing.",
      forbidden: "Sign in with your candidate account to confirm.",
      failed:
        "The confirmation did not go through. Please try again in a moment.",
    },
    retry: "Try again",
    profileReply: {
      title: "Answer in one click",
      bac: (section: string) => `I have a ${section} baccalaureate.`,
      interest: (label: string) => `What interests me: ${label}.`,
      guided: "Fill in the guided orientation path",
    },
    account: {
      title: "Keep this conversation",
      text: "Sign in or create an account to link this conversation to your profile and carry on with your application.",
      open: "Sign in or create an account",
      close: "Later",
      register: "Create an account",
      login: "Sign in",
      email: "E-mail address",
      password: "Password",
      passwordHint: "At least 8 characters for a new account.",
      consent:
        "I agree that this conversation is linked to my candidate profile.",
      privacy: "Your data",
      submitRegister: "Create my account and link",
      submitLogin: "Sign in and link",
      submitLink: "Link this conversation",
      pending: "One moment…",
      signedIn:
        "You are signed in. Do you want to link this conversation to your profile?",
      linked: "Conversation linked to your profile. You can carry on.",
      errors: {
        fields:
          "Enter a valid e-mail address and a password (at least 8 characters for a new account).",
        consent: "Your agreement is needed to link the conversation.",
        exists: "An account already exists with this e-mail address. Sign in.",
        invalid: "Incorrect e-mail address or password.",
        rate: "Too many attempts. Wait a minute.",
        server: "The service is not responding. Try again in a moment.",
        notCandidate:
          "This is not a candidate account: it cannot be linked to a conversation.",
        expired:
          "The conversation has expired and can no longer be linked. Ask your question again.",
        link: "Your account is ready, but linking failed. Try again.",
      },
    },
    pageText:
      "Answers rely on official IIT and ISB documents. Confirm admissions and fees with the school before taking any step.",
    errors: {
      rate: "You are sending too many messages. Wait a minute before trying again.",
      timeout:
        "The assistant is taking too long to answer. Try again in a moment.",
      unavailable:
        "The assistant is unavailable right now. Try again in a few minutes.",
      session: "Could not start a conversation.",
    },
  },
  login: {
    metaTitle: "Sign in",
    title: "Sign in",
    text: "Access your space with your account's e-mail address.",
    email: "E-mail address",
    password: "Password",
    show: "Show password",
    hide: "Hide password",
    emailInvalid: "Enter a valid e-mail address.",
    passwordMissing: "Enter your password.",
    submit: "Sign in",
    pending: "Signing in…",
    failed: "Sign-in failed.",
    emailPlaceholder: "example@domain.com",
    passwordPlaceholder: "Enter your password",
    invalid: "Incorrect e-mail address or password.",
    serverError:
      "The sign-in service is not responding. Try again in a moment.",
    noAccount: "No account yet?",
    noAccountText:
      "There is no direct sign-up: your candidate account is created with your pre-registration application, after your explicit consent. Start with your orientation.",
    startOrientation: "Start my orientation",
    checkEligibility: "Check my eligibility",
    staffNote: "Staff accounts are created by the platform administrator.",
  },
  privacy: {
    title: "Privacy and cookies",
    intro:
      "This page describes what the orientation space stores and why. It does not cover the institutions' own websites.",
    sections: [
      {
        title: "Conversation with the assistant",
        text: "A conversation session opens with your first message; its identifier is kept in a secure (HttpOnly) cookie. The displayed thread is kept in your browser tab and disappears when you close it.",
      },
      {
        title: "Pre-registration",
        text: "Your candidate application is only created with your explicit consent, given during the conversation. It is then reviewed by the academic team of the chosen school.",
      },
      {
        title: "Sign-in",
        text: "Sign-in uses secure (HttpOnly) cookies and cross-site request forgery (CSRF) protection. No password is stored in the browser.",
      },
      {
        title: "Preferences",
        text: "Your language is stored in a cookie and your theme (light, dark or system) in the browser's local storage. They are only used for display.",
      },
    ],
  },
}
