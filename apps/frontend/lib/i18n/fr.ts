// Interface text. Programs, admission conditions and sources come from the API and stay in French,
// the language in which the schools publish them.
export const fr = {
  meta: {
    title: "Orientation — Groupe NAU Sfax",
    description:
      "Choisissez votre formation à l'IIT ou à l'ISB, écoles du groupe NAU à Sfax, avec un assistant d'orientation qui s'appuie sur les documents officiels.",
  },
  brand: {
    tagline: "Espace orientation",
    home: "Groupe NAU, espace orientation : accueil",
  },
  nav: {
    label: "Navigation principale",
    home: "Accueil",
    programs: "Formations",
    allPrograms: "Toutes les formations",
    programsOf: "Formations de l'",
    institutions: "Établissements",
    allInstitutions: "Tous les établissements",
    admission: "Admission",
    faq: "Questions fréquentes",
    assistant: "Assistant",
    openMenu: "Ouvrir le menu",
    closeMenu: "Fermer le menu",
  },
  prefs: {
    language: "Langue",
    theme: "Thème",
    light: "Clair",
    dark: "Sombre",
    system: "Système",
  },
  account: {
    signIn: "Se connecter",
    mySpace: "Mon espace",
    signOut: "Déconnexion",
  },
  hero: {
    badge: "Assistant d'orientation intelligent",
    titleLead: "Votre orientation académique avec l'",
    titleAccent: "IA",
    text: "Formations, conditions d'admission et préinscription à l'Institut International de Technologie et à l'International School of Business, expliquées à partir des documents officiels.",
    ctaChat: "Discuter avec l'assistant",
    ctaPrograms: "Explorer les formations",
    imageAlt: "Le bâtiment du campus NAU à Sfax, qui accueille l'IIT et l'ISB",
    trust: [
      {
        title: "Informations officielles",
        text: "Issues des sites de l'IIT et de l'ISB",
      },
      { title: "Votre langue", text: "Français, tunisien ou Arabizi" },
      {
        title: "Orientation personnalisée",
        text: "Selon votre bac et vos intérêts",
      },
    ],
  },
  group: {
    title: "Les établissements du groupe NAU",
    text: "North American Private University réunit quatre établissements à Sfax, route de Tunis km 10 et route Mharza km 1,5.",
    website: "Site officiel",
    onPlatform: "Formations sur cette plateforme",
    seePrograms: "Voir les formations",
    source: "Liste publiée sur nau.tn",
  },
  institutions: {
    IIT: {
      name: "Institut International de Technologie",
      summary:
        "École d'ingénieurs : cycle préparatoire, licences, mastères et filières ingénieur, dont génie informatique et génie industriel labellisés par l'ASIIN.",
    },
    ISB: {
      name: "International School of Business",
      summary:
        "École de commerce agréée par le ministère de l'Enseignement supérieur, aux programmes d'administration des affaires accrédités par l'IACBE.",
    },
    ISA: {
      name: "International School of Architecture",
      summary:
        "Département architecture de l'IIT, qui assure une formation en architecture agréée par le ministère de l'Enseignement supérieur.",
    },
    NAUE: {
      name: "NAU Executive Training Institute",
      summary:
        "Formation continue : technologie, ingénierie, business, langues et soft skills, avec des programmes Full Stack, DevOps ou Data science.",
    },
  },
  highlights: {
    title: "Reconnaissances",
    items: [
      "Label EURO-INF® en génie informatique et label EUR-ACE® en génie industriel, attribués à l'IIT par l'ASIIN.",
      "Programmes d'administration des affaires de l'ISB accrédités par l'IACBE.",
      "Formation en architecture de l'IIT (ISA) agréée par le ministère de l'Enseignement supérieur.",
    ],
    source: "Source",
  },
  features: {
    title: "Ce que vous pouvez faire ici",
    text: "Un seul espace pour vous informer, vérifier vos chances et suivre votre dossier jusqu'à l'entretien.",
    items: [
      {
        title: "Poser vos questions",
        text: "Un assistant qui répond à partir des documents officiels des écoles.",
        points: [
          "En français, en tunisien ou en Arabizi",
          "Disponible en bulle sur chaque page ou en plein écran",
          "La même conversation, où que vous soyez sur le site",
        ],
        action: "Ouvrir l'assistant",
      },
      {
        title: "Explorer les formations",
        text: "Le catalogue publié par l'IIT et l'ISB, avec les conditions d'accès.",
        points: [
          "Filtres par établissement et par type de diplôme",
          "Recherche par nom ou par domaine",
          "Chaque condition renvoie à sa source officielle",
        ],
        action: "Voir les formations",
      },
      {
        title: "Vérifier votre admissibilité",
        text: "Comparez votre baccalauréat aux conditions publiées.",
        points: [
          "Section et moyenne du bac",
          "Réponse immédiate, expliquée",
          "La décision finale revient à l'établissement",
        ],
        action: "Vérifier",
      },
      {
        title: "Suivre votre parcours",
        text: "Après la préinscription, votre espace candidat.",
        points: [
          "Compte créé avec votre accord, pendant la préinscription",
          "Suivi du dossier et de l'entretien",
          "Connexion sécurisée par e-mail et mot de passe",
        ],
        action: "Mon espace",
      },
    ],
  },
  programs: {
    title: "Les formations",
    text: "Les conditions et les frais affichés sont ceux publiés par chaque école. Ouvrez la fiche d'une formation pour voir son programme, ses prérequis, ses frais de scolarité et ses modalités de paiement.",
    search: "Rechercher une formation",
    searchPlaceholder: "Informatique, gestion, ingénieur…",
    institution: "Établissement",
    type: "Type de diplôme",
    all: "Tous",
    results: (count: number) =>
      count === 0
        ? "Aucune formation"
        : count === 1
          ? "1 formation"
          : `${count} formations`,
    empty: "Aucune formation ne correspond à ces critères.",
    reset: "Effacer les filtres",
    years: (count: number) => `${count} ans`,
    details: "Conditions d'admission",
    hideDetails: "Masquer les conditions",
    sections: "Sections du baccalauréat acceptées",
    minAverage: (value: string) => `Moyenne minimale : ${value}/20`,
    notPublished: "Conditions d'admission pas encore publiées.",
    source: "Source officielle",
    verified: (date: string) => `vérifiée le ${date}`,
    unavailable:
      "Le catalogue est momentanément indisponible. Consultez les sites officiels de l'IIT et de l'ISB, ou réessayez dans quelques minutes.",
    sheet: "Voir la fiche, le programme et les tarifs",
    publishedIn: "",
  },
  programSheet: {
    back: "Toutes les formations",
    catalogueTitle: "Catalogue des formations",
    catalogueText:
      "Les formations publiées par les établissements du Groupe NAU : programme, conditions d'admission, frais de scolarité et modalités de paiement.",
    nav: "Sections de la fiche",
    overview: "Présentation",
    careers: "Débouchés professionnels",
    programme: "Programme",
    specialties: "Spécialités",
    subjects: "Matières",
    year: (count: number) => (count === 1 ? "1re année" : `${count}e année`),
    semester: (count: number) => `Semestre ${count}`,
    credits: (value: string) => `${value} crédits`,
    noSubjects: "Le programme détaillé n'est pas encore publié.",
    admission: "Admission et prérequis",
    pathways: "Poursuite d'études",
    fees: "Frais de scolarité et modalités de paiement",
    feeYear: (year: string) => `Année universitaire ${year}`,
    paymentTerms: "Modalités de paiement",
    noFees:
      "Les frais de scolarité de cette formation ne sont pas encore publiés. Contactez l'établissement ou posez la question à l'assistant.",
    feesNote:
      "Montants publiés par l'établissement : ils peuvent évoluer d'une année à l'autre.",
    apply: "Se préinscrire",
    askAssistant: "Poser une question à l'assistant",
    checkEligibility: "Vérifier mon admissibilité",
    unavailable:
      "Cette fiche est momentanément indisponible. Réessayez dans quelques minutes.",
  },
  programTypes: {
    prepa: "Cycle préparatoire",
    licence: "Licence",
    ingenieur: "Cycle ingénieur",
    mastere: "Mastère",
    autre: "Autre formation",
  } as Record<string, string>,
  admission: {
    title: "Admission, de la question à l'entretien",
    steps: [
      {
        title: "Discutez avec l'assistant",
        text: "Décrivez votre baccalauréat et vos centres d'intérêt.",
      },
      {
        title: "Comparez les formations",
        text: "Durée, débouchés et conditions publiées par chaque école.",
      },
      {
        title: "Préinscrivez-vous",
        text: "Votre dossier est créé avec votre accord, puis examiné par l'équipe pédagogique.",
      },
      {
        title: "Passez l'entretien",
        text: "La décision d'admission revient au responsable de l'école.",
      },
    ],
  },
  eligibility: {
    section: "Section du baccalauréat",
    average: "Moyenne /20",
    averageHelp: "Moyenne générale du bac, entre 0 et 20.",
    unavailable:
      "La vérification d'admissibilité sera disponible dès que le catalogue répondra.",
    bacSections: {
      Mathématiques: "Mathématiques",
      "Sciences expérimentales": "Sciences expérimentales",
      "Sciences techniques": "Sciences techniques",
      "Sciences de l'informatique": "Sciences de l'informatique",
      "Économie et gestion": "Économie et gestion",
      Lettres: "Lettres",
      Sport: "Sport",
    } as Record<string, string>,
  },
  wizard: {
    title: "Votre orientation, pas à pas",
    text: "Décrivez votre parcours : nous vous proposons des formations du catalogue officiel, puis nous comparons votre bac aux conditions publiées par chaque école.",
    steps: ["Niveau", "Diplôme", "Intérêts", "Établissement", "Résultats"],
    progress: (step: number, total: number) => `Étape ${step} sur ${total}`,
    back: "Retour",
    next: "Continuer",
    showResults: "Voir mes recommandations",
    restart: "Recommencer",
    edit: "Modifier",
    levelTitle: "Où en êtes-vous dans vos études ?",
    levels: {
      bac: {
        title: "Baccalauréat",
        text: "En terminale ou bachelier : accès au cycle préparatoire et aux licences.",
      },
      prepa: {
        title: "Cycle préparatoire terminé",
        text: "Diplôme du cycle préparatoire (MP, PC ou PT) : accès au cycle ingénieur.",
      },
      licence: {
        title: "Licence obtenue",
        text: "Licence dans l'une des spécialités publiées par l'école : accès au cycle ingénieur.",
      },
    },
    levelSource: "D'après les prérequis publiés par les écoles.",
    diplomaTitle: "Votre baccalauréat",
    diplomaText:
      "Votre section et votre moyenne servent uniquement à les comparer aux conditions publiées.",
    averageUnknown: "Je ne connais pas encore ma moyenne",
    averageInvalid: "Saisissez une moyenne entre 0 et 20.",
    diploma: "Diplôme obtenu après le bac",
    diplomaPlaceholder: "Ex. : licence en informatique de gestion",
    goalLabel: "Votre objectif (facultatif)",
    goalPlaceholder:
      "Ex. : devenir ingénieur logiciel, travailler dans la finance…",
    whyGoal: (goal: string) => `Votre objectif : ${goal}`,
    interestsTitle: "Qu'est-ce qui vous intéresse ?",
    interestsText: "Choisissez un ou plusieurs domaines.",
    interests: {
      computing: "Informatique et numérique",
      engineering: "Ingénierie et technologie",
      business: "Gestion et commerce",
      sciences: "Mathématiques et sciences",
    },
    schoolTitle: "Avez-vous une préférence d'établissement ?",
    anySchool: "Pas de préférence",
    resultsTitle: "Formations recommandées pour vous",
    resultsText:
      "Trois éléments distincts pour chaque formation : pourquoi elle vous correspond, ce que disent les conditions publiées, et qui décide de l'admission.",
    noResults:
      "Aucune formation du catalogue ne correspond à ce niveau et à cet établissement. Essayez sans préférence d'établissement, ou parlez-en avec l'assistant.",
    whyTitle: "Pourquoi cette formation",
    whyLevel: "Accessible après votre niveau d'études",
    whyInterest: (interests: string) =>
      `Correspond à vos intérêts : ${interests}`,
    whySchool: "Dans l'établissement que vous avez choisi",
    conditionsTitle: "Conditions publiées",
    decisionTitle: "Décision d'admission",
    decisionText:
      "Prise par l'établissement après étude de votre dossier et entretien. Aucun résultat de cette page ne vaut admission.",
    status: {
      eligible: "Conditions publiées remplies",
      not_eligible: "Conditions publiées non remplies",
      to_check: "À vérifier",
      insufficient: "Informations insuffisantes",
      no_average: "Moyenne à compléter",
      error: "Vérification indisponible",
    },
    statusText: {
      eligible:
        "Votre section et votre moyenne correspondent à toutes les conditions publiées.",
      not_eligible: "Au moins une condition publiée n'est pas remplie.",
      to_check:
        "Les conditions publiées ne permettent pas de conclure à partir de votre bac seul.",
      insufficient:
        "L'établissement n'a pas encore publié de conditions d'admission pour cette formation.",
      no_average:
        "Indiquez votre moyenne pour la comparer aux conditions publiées.",
      error:
        "Le service de vérification ne répond pas. Réessayez dans un instant.",
    },
    checks: {
      bac_section: {
        met: "Votre section fait partie des sections acceptées",
        unmet: "Votre section ne figure pas parmi les sections acceptées",
      },
      min_bac_average: {
        met: "Votre moyenne atteint la moyenne minimale publiée",
        unmet: "Votre moyenne est inférieure à la moyenne minimale publiée",
      },
    },
    unverified: {
      bac_section: "Aucune liste de sections n'est publiée.",
      min_bac_average:
        "Aucune moyenne minimale n'est publiée : votre moyenne n'est comparée à aucun seuil.",
      prerequisites:
        "D'autres conditions sont publiées et doivent être examinées par l'établissement :",
    },
    nextTitle: "Prochaines étapes",
    nextChat: "Discuter de ces résultats avec l'assistant",
    nextSource: "Lire les conditions officielles",
    nextSchool: "Contacter l'établissement",
    missingTitle: "Informations à compléter",
    missingText: "Plus votre profil est précis, plus la recommandation l'est.",
    complete: "Compléter",
    missing: {
      average:
        "Votre moyenne du bac n'est pas renseignée : l'éligibilité ne peut pas être vérifiée.",
      diploma: "Précisez votre diplôme pour affiner la recommandation.",
      goal: "Indiquez votre objectif professionnel.",
      prerequisites:
        "Certaines conditions (prérequis) sont à vérifier auprès de l'établissement.",
    },
    chatHint:
      "Votre profil et ces résultats sont joints à votre message ; vous pouvez le modifier avant de l'envoyer.",
  },
  faq: {
    title: "Questions fréquentes",
    items: [
      {
        q: "Faut-il un compte pour utiliser l'assistant ?",
        a: "Non. L'assistant, le catalogue et la vérification d'admissibilité sont ouverts à tous. Le compte candidat n'est créé qu'au moment de la préinscription.",
      },
      {
        q: "Les réponses de l'assistant sont-elles officielles ?",
        a: "L'assistant s'appuie sur les documents publiés par l'IIT et l'ISB, mais il peut se tromper. Vérifiez toujours les conditions et les frais auprès de l'établissement : la décision d'admission lui revient.",
      },
      {
        q: "Où trouver les frais de scolarité ?",
        a: "Ils ne figurent pas encore au catalogue de la plateforme. L'IIT les publie sur sa page « Procédure et frais d'inscription ».",
        link: {
          label: "Procédure et frais d'inscription (iit.tn)",
          href: "https://iit.tn/test/procedure-et-frais-dinscription/",
        },
      },
      {
        q: "Comment se passe la préinscription ?",
        a: "Pendant la conversation, l'assistant vous propose de créer votre dossier. Il n'est enregistré qu'avec votre accord explicite, puis examiné par l'équipe pédagogique, qui vous propose un entretien.",
      },
      {
        q: "Dans quelle langue puis-je écrire ?",
        a: "En français, en dialecte tunisien ou en Arabizi (tunisien écrit en lettres latines).",
      },
    ],
  },
  footer: {
    description:
      "Espace d'orientation pour les futurs étudiants des établissements du groupe North American Private University, à Sfax.",
    institutions: "Établissements",
    orientation: "Orientation",
    contact: "Contact du groupe",
    social: "Réseaux sociaux du groupe",
    address: [
      "Route de Tunis km 10, Technopole El Ons, Sfax",
      "Route Mharza km 1,5, Sfax",
    ],
    privacy: "Confidentialité et cookies",
    rights:
      "Logos et contenus institutionnels : North American Private University Co. et ses établissements.",
  },
  chat: {
    title: "Assistant d'orientation",
    subtitle: "Groupe NAU, IIT et ISB",
    open: "Besoin d'aide ?",
    close: "Réduire",
    minimize: "Réduire l'assistant",
    fullscreen: "Ouvrir en plein écran",
    greeting:
      "Bonjour ! Je suis l'assistant d'orientation de l'IIT et de l'ISB. Posez votre question en français, en tunisien ou en Arabizi.",
    suggestionsLabel: "Questions suggérées",
    suggestions: [
      {
        label: "Conditions d'admission",
        question:
          "Quelles sont les conditions d'admission à l'IIT et à l'ISB ?",
      },
      {
        label: "Formations disponibles",
        question: "Quelles formations proposent l'IIT et l'ISB ?",
      },
      {
        label: "Frais de scolarité",
        question: "Quels sont les frais de scolarité ?",
      },
      {
        label: "Documents requis",
        question: "Quels documents faut-il fournir pour la préinscription ?",
      },
    ],
    log: "Conversation avec l'assistant",
    input: "Votre question",
    placeholder: "Écrivez votre question…",
    send: "Envoyer",
    you: "Vous : ",
    assistant: "Assistant : ",
    typing: "L'assistant rédige sa réponse",
    sources: "Sources officielles",
    source: "Source",
    now: "Maintenant",
    emptyTitle: "Votre espace d’orientation",
    emptyText:
      "Posez votre question ci-dessous, ou choisissez un sujet dans les suggestions rapides.",
    keyboardHint:
      "Entrée pour envoyer · Maj + Entrée pour un retour à la ligne",
    navLabel: "Navigation de l’assistant",
    newConversation: "Nouvelle conversation",
    collapse: "Réduire le panneau latéral",
    expand: "Ouvrir le panneau latéral",
    history: "Mes conversations",
    current: "Conversation en cours",
    historyEmpty: "Votre conversation apparaîtra ici.",
    quick: "Suggestions rapides",
    openMenu: "Ouvrir le menu",
    closeMenu: "Fermer le menu",
    stop: "Arrêter la réponse",
    searching: "Recherche dans les documents officiels…",
    queued: "Votre question est en file d’attente…",
    writing: "Rédaction de la réponse…",
    verifying: "Vérification des sources en cours",
    noSource: "Aucune source officielle",
    clarification: "Précision demandée",
    tools: {
      label: "Réponse tirée de",
      rechercher_formations: "Catalogue publié",
      conditions_admission: "Catalogue publié",
      frais_formation: "Catalogue publié",
      rechercher_documents: "Documents officiels",
      orienter_candidat: "Orientation",
      preinscrire: "Préinscription",
      reserver_entretien: "Rendez-vous d'entretien",
    },
    confirmation: {
      title: "Vérifiez avant de confirmer",
      confirmed: "Confirmé",
      cancelled: "Annulé : rien n'a été enregistré",
      expired: "Expiré : redemandez à l'assistant",
      remaining: (minutes: number, seconds: string) =>
        `Expire dans ${minutes} min ${seconds} s`,
      action: "Action",
      actions: {
        soumettre: "Envoyer votre préinscription",
        reserver: "Réserver ce rendez-vous d'entretien",
      } as Record<string, string>,
      fields: {
        program_id: "Formation",
        first_name: "Prénom",
        last_name: "Nom",
        birth_date: "Date de naissance",
        phone: "Téléphone",
        city: "Ville",
        bac_section: "Section du bac",
        bac_average: "Moyenne du bac",
        bac_year: "Année du bac",
        date: "Date",
        heure: "Heure",
        lieu: "Lieu",
        formation: "Formation",
      } as Record<string, string>,
      notices: {
        soumettre:
          "Rien n'est envoyé avant votre clic. En confirmant, vous acceptez le traitement de vos données pour votre candidature. Pour corriger, écrivez par exemple « ville : Sousse ».",
        reserver:
          "Rien n'est réservé avant votre clic. Le créneau reste libre pour les autres candidats jusque-là.",
      } as Record<string, string>,
      confirm: "Confirmer",
      cancel: "Annuler",
      pending: "Un instant…",
      savedNote: "C'est fait : la réponse de l'assistant suit ci-dessous.",
      cancelledNote: "Vous pouvez redemander à tout moment.",
      expiredNote:
        "Le délai est passé : la demande n'est plus valable. Rien n'a été enregistré.",
      cancelledReply: "D'accord, je n'ai rien enregistré.",
      forbidden: "Connectez-vous avec votre compte candidat pour confirmer.",
      failed: "La confirmation n'a pas abouti. Réessayez dans un instant.",
    },
    retry: "Réessayer",
    profileReply: {
      title: "Répondez en un clic",
      bac: (section: string) => `J'ai un bac ${section}.`,
      interest: (label: string) => `Ce qui m'intéresse : ${label}.`,
      guided: "Remplir le parcours d'orientation guidé",
    },
    account: {
      title: "Retrouvez cette conversation",
      text: "Connectez-vous ou créez un compte pour associer cette conversation à votre profil et poursuivre votre parcours.",
      open: "Se connecter ou créer un compte",
      close: "Plus tard",
      register: "Créer un compte",
      login: "Se connecter",
      email: "Adresse e-mail",
      password: "Mot de passe",
      passwordHint: "8 caractères minimum pour un nouveau compte.",
      consent:
        "J'accepte que cette conversation soit associée à mon profil candidat.",
      privacy: "Vos données",
      submitRegister: "Créer mon compte et associer",
      submitLogin: "Me connecter et associer",
      submitLink: "Associer cette conversation",
      pending: "Un instant…",
      signedIn:
        "Vous êtes connecté. Voulez-vous associer cette conversation à votre profil ?",
      linked: "Conversation associée à votre profil. Vous pouvez poursuivre.",
      errors: {
        fields:
          "Saisissez une adresse e-mail valide et un mot de passe (8 caractères minimum pour un nouveau compte).",
        consent: "Votre accord est nécessaire pour associer la conversation.",
        exists:
          "Un compte existe déjà avec cette adresse e-mail. Connectez-vous.",
        invalid: "Adresse e-mail ou mot de passe incorrect.",
        rate: "Trop de tentatives. Patientez une minute.",
        server: "Le service ne répond pas. Réessayez dans un instant.",
        notCandidate:
          "Ce compte n'est pas un compte candidat : il ne peut pas être associé à une conversation.",
        expired:
          "La conversation a expiré et ne peut plus être associée. Posez votre question à nouveau.",
        link: "Votre compte est prêt, mais l'association a échoué. Réessayez.",
      },
    },
    pageText:
      "Les réponses s'appuient sur les documents officiels de l'IIT et de l'ISB. Vérifiez les admissions et les frais auprès de l'établissement avant toute démarche.",
    errors: {
      rate: "Vous envoyez trop de messages. Patientez une minute avant de réessayer.",
      timeout:
        "L'assistant met trop de temps à répondre. Réessayez dans un instant.",
      unavailable:
        "L'assistant est indisponible pour le moment. Réessayez dans quelques minutes.",
      session: "Impossible d'ouvrir une conversation.",
    },
  },
  login: {
    metaTitle: "Connexion",
    title: "Connexion",
    text: "Accédez à votre espace avec l'adresse e-mail de votre compte.",
    email: "Adresse e-mail",
    password: "Mot de passe",
    show: "Afficher le mot de passe",
    hide: "Masquer le mot de passe",
    emailInvalid: "Saisissez une adresse e-mail valide.",
    passwordMissing: "Saisissez votre mot de passe.",
    submit: "Se connecter",
    pending: "Connexion…",
    failed: "Connexion impossible.",
    emailPlaceholder: "exemple@domaine.com",
    passwordPlaceholder: "Saisissez votre mot de passe",
    invalid: "Adresse e-mail ou mot de passe incorrect.",
    serverError:
      "Le service de connexion ne répond pas. Réessayez dans un instant.",
    noAccount: "Pas encore de compte ?",
    noAccountText:
      "Il n'y a pas d'inscription directe : le compte candidat est créé avec votre dossier de préinscription, après votre accord explicite. Commencez par votre orientation.",
    startOrientation: "Commencer mon orientation",
    checkEligibility: "Vérifier mon admissibilité",
    staffNote:
      "Comptes du personnel : créés par l'administrateur de la plateforme.",
  },
  privacy: {
    title: "Confidentialité et cookies",
    intro:
      "Cette page décrit les données que l'espace orientation enregistre et pourquoi. Elle ne concerne pas les sites des établissements.",
    sections: [
      {
        title: "Conversation avec l'assistant",
        text: "Une session de conversation est ouverte à votre premier message ; son identifiant est conservé dans un cookie sécurisé (HttpOnly). Le fil de discussion affiché est gardé dans l'onglet de votre navigateur et disparaît à sa fermeture.",
      },
      {
        title: "Préinscription",
        text: "Votre dossier de candidat n'est créé qu'avec votre accord explicite, recueilli pendant la conversation. Il est ensuite examiné par l'équipe pédagogique de l'établissement choisi.",
      },
      {
        title: "Connexion",
        text: "La connexion utilise des cookies sécurisés (HttpOnly) et une protection contre les requêtes intersites (CSRF). Aucun mot de passe n'est conservé dans le navigateur.",
      },
      {
        title: "Préférences",
        text: "La langue choisie est enregistrée dans un cookie et le thème (clair, sombre ou système) dans le stockage local du navigateur. Ils ne servent qu'à l'affichage.",
      },
    ],
  },
}

export type Messages = typeof fr
