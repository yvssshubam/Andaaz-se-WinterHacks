// Every word the cook sees, in one place so it can be reviewed. Everyday Hindi.
// A test checks that no string has a double space or an em dash.

export const S = {
  appName: "अंदाज़ से",

  gateTitle: "पहले अपने बर्तन सेट करें",
  gateBody: "रिकॉर्ड करने से पहले अपने बर्तन सेट करने होते हैं।",
  gateButton: "बर्तन सेट करें",
  gateCheckFailed: "जाँच नहीं हो पाई। इंटरनेट देखकर फिर कोशिश करें।",
  // DEV-ONLY-BEGIN
  devSkip: "अभी छोड़ें (सिर्फ़ डेवलपमेंट के लिए)",
  // DEV-ONLY-END

  // ---- Utensil setup (S12a). The Hindi is mine, not approved: the user to read it. ----
  kitchenTitle: "आपके बर्तन",
  kitchenLocked: "इस फ़ोन पर आपके बर्तन खुल नहीं सकते।",
  kitchenError: "यह हो नहीं पाया। इंटरनेट देखकर फिर कोशिश करें।",
  groupMeasuresWith: "जिनसे नापती हैं",
  groupCooksIn: "जिनमें पकाती हैं",
  groupOthers: "बाकी",
  kindNames: {
    katori: "कटोरी", chammach: "चम्मच", glass: "गिलास", karchi: "करछी", cup: "कप",
    kadai: "कड़ाही", tawa: "तवा", pan: "पैन", cooker: "कुकर", patila: "पतीला",
    plate: "थाली", bowl: "कटोरा", other: "कोई और",
  },
  whatIsThis: "यह क्या है?",
  whatDoYouCallIt: "आप इसे क्या कहती हैं? (ज़रूरी नहीं)",
  namePlaceholder: "जैसे: बड़ी कटोरी",
  addAnotherName: "एक और नाम",
  takePhoto: "फ़ोटो खींचें",
  photoSaved: "फ़ोटो रख ली गई",
  save: "सेव करें",
  addUtensil: "बर्तन जोड़ें",
  remove: "हटाएँ",
  change: "बदलें",
  sizeUnknown: "साइज़ पता नहीं",
  sizeApproximate: (low, high) => `अंदाज़ा: लगभग ${low} से ${high} मिली`,
  sizeSaid: (low, high) => `आपने बताया: लगभग ${low} से ${high} मिली`,
  measureIt: "नापें",
  weighOne: "एक बार तौलें",
  weighHelp: "इसे ऊपर तक समतल भरें, फिर तौलें। यह उसी चीज़ के लिए गिना जाएगा।",
  weighFood: "इसमें क्या भरा है?",
  weighGrams: "कितने ग्राम?",
  weighedLine: (food, grams) => `${food}: ${grams} ग्राम, समतल`,
  myWords: "मेरे शब्द",
  wordSaid: "मैं ऐसे कहती हूँ",
  wordMeans: "इसका मतलब",
  forget: "भूल जाएँ",
  rememberedNames: "याद रखे हुए नाम",
  linkState: { automatic: "अपने आप", confirmed_earlier: "पहले आपने बताया", confirmed: "आपने बताया", ask: "हर बार पूछेंगे" },
  setupDone: "हो गया",
  addOneFirst: "पहले कम से कम एक बर्तन जोड़ें",

  homeRecord: "रिकॉर्ड करें",
  homeUpload: "वीडियो अपलोड करें",

  questionsTitle: "शुरू करने से पहले",
  questionEdited: "क्या यह एडिट की हुई है?",
  yes: "हाँ",
  no: "नहीं",
  questionPeople: "कितने लोगों के लिए?",
  optional: "ज़रूरी नहीं",
  next: "आगे",
  back: "वापस",
  tryAgain: "फिर कोशिश करें",

  record: "रिकॉर्ड करें",
  nextPart: "अगला हिस्सा",
  finish: "ख़त्म",
  partNow: (n) => `हिस्सा ${n}`,
  timeLeft: "इस हिस्से में बचा समय",
  timeOver: "समय पूरा हुआ",
  cueOneMinute: "1 मिनट बचा है, यह स्टेप पूरा करें",
  cueSoftCap: "रुकिए, अब हिस्सा ख़त्म करें",
  cueAutoNext: "यह हिस्सा बहुत लंबा हो गया। अगला हिस्सा शुरू कर रहे हैं।",
  recordingStopped: "रिकॉर्डिंग रुक गई। अब तक का हिस्सा रख लिया गया है।",
  cameraDenied: "कैमरा और माइक की अनुमति दें।",
  cameraMissing: "इस फ़ोन पर रिकॉर्डिंग नहीं हो सकती।",

  partSent: (n) => `हिस्सा ${n} भेजा गया`,
  partSending: (n) => `हिस्सा ${n} भेजा जा रहा है`,
  partWaiting: (n) => `हिस्सा ${n} भेजने की बारी का इंतज़ार`,
  partNotSent: (n) => `हिस्सा ${n} भेजा नहीं गया`,
  resendOrRemove: (n) => `हिस्सा ${n} भेजा नहीं गया। पहले उसे फिर से भेजें या हटाएँ।`,
  resendOrRemoveSome: "कोई हिस्सा भेजा नहीं गया। पहले उसे फिर से भेजें या हटाएँ।",
  partStarted: (n) => `हिस्सा ${n} शुरू हुआ`,
  resend: "फिर से भेजें",
  remove: "हटाएँ",
  keep: "रहने दें",
  discardPart: (n) =>
    `हिस्सा ${n} अभी भेजा नहीं गया है। इसे हटाने पर यह रिकॉर्डिंग मिट जाएगी। पहले भेजे गए हिस्से सुरक्षित रहेंगे। हटाया हुआ वापस नहीं आ सकता।`,
  removeAll: "पूरी रिकॉर्डिंग हटाएँ",
  discardAllTitle: "पूरी रिकॉर्डिंग हटा दें?",
  discardAllBody: "इस रिकॉर्डिंग के सारे हिस्से और उनसे बना सब कुछ मिट जाएगा। हटाया हुआ वापस नहीं आ सकता।",
  discardFailed: "हटाया नहीं जा सका। इंटरनेट देखकर फिर कोशिश करें।",
  sending: "भेज रहे हैं…",
  stillWorking: "रिकॉर्डिंग पर काम चल रहा है, थोड़ी देर बाद देखें",
  tapFinish: `सब भेज दिया गया है। अब "ख़त्म" दबाएँ।`,
  finishedSending: "रिकॉर्डिंग भेज दी गई है।",

  resumeTitle: (minutes) => `आपकी एक अधूरी रिकॉर्डिंग है (${minutes} मिनट)`,
  resumeContinue: "जारी रखें",
  resumeFinish: "इसी के साथ ख़त्म करें",

  uploadAllAtOnce: "पूरी रिकॉर्डिंग एक साथ",
  uploadInParts: "हिस्सों में",
  addPart: (n) => `हिस्सा ${n} जोड़ें`,
  pickFile: "फ़ाइल चुनें",
  discardLast: "आख़िरी हिस्सा हटाएँ",
  olderThan: (n) => `यह हिस्सा ${n} से पुराना लगता है।`,
  tooLong: (minutes) =>
    `यह रिकॉर्डिंग ${minutes} मिनट की है। एक रेसिपी में ज़्यादा से ज़्यादा 60 मिनट हो सकते हैं।`,
  wrongFormat: "यह फ़ाइल नहीं चल सकती। MP4, MOV, M4A, MP3, Ogg, WebM या WAV चुनें।",
  pickSameFile: (name) => `वही फ़ाइल फिर से चुनें (${name})`,
  notSameFile: "यह वही फ़ाइल नहीं है। वही फ़ाइल चुनें जो पहले चुनी थी।",

  lowSpace: "फ़ोन में जगह कम है। रिकॉर्डिंग अधूरी रह सकती है। पहले कुछ जगह खाली करें।",
  recordAnyway: "फिर भी रिकॉर्ड करें",
  spaceRanOut: "फ़ोन में जगह ख़त्म हो गई। अब तक की रिकॉर्डिंग रख ली गई है।",

  errorOver60: "यह रेसिपी 60 मिनट से लंबी हो जाएगी।",
  errorDaily: "आज की सीमा पूरी हो गई। कल फिर कोशिश करें।",
  errorGeneric: "भेजा नहीं जा सका।",

  // The model notice. Shown before recording or uploading whenever the site is built with a model on.
  // Wording approved by the user, 2026-12-20: spoken and typed words.
  modelNotice:
    "इस रेसिपी को समझने के लिए आपकी बोली हुई और यहाँ लिखी हुई बातें Groq को भेजी जा सकती हैं, जो AWS सिडनी से बाहर है। आपकी आवाज़ या वीडियो कभी नहीं भेजा जाता।",

  // After Finish. Proposed wording: the approved Hindi of these screens was not in the repository.
  workingOnParts: "हिस्सों पर काम चल रहा है।",
  makingRecipe: "रेसिपी बन रही है। इसमें कुछ मिनट लग सकते हैं। आप यह पन्ना बंद कर सकती हैं।",
  waitingForServer: "रिकॉर्डिंग पर काम शुरू हो रहा है।",
  recipeReady: "रेसिपी का पहला रूप तैयार है।",
  recipePageNotBuilt: "इसे दिखाने वाला पन्ना अभी बना नहीं है।",
  partFailed: (n) => `हिस्सा ${n} पर काम नहीं हो पाया।`,
  retriesLeft: (n) => (n === 1 ? "1 बार और कोशिश हो सकती है" : `${n} बार और कोशिश हो सकती है`),
  retryPart: "इसी हिस्से को फिर आज़माएँ",
  leaveOut: "इसके बिना आगे बढ़ें",
  leaveOutNote: "इसके बिना बनी रेसिपी में यह हिस्सा नहीं होगा।",
  runFailed: "रेसिपी बन नहीं पाई। आपकी रिकॉर्डिंग सुरक्षित है।",
  noSpeech: (n) => `हिस्सा ${n} में कोई आवाज़ नहीं मिली।`,
  rulesOnlyNote:
    "इस बार रेसिपी सिर्फ़ नियमों से समझी गई है, किसी मॉडल की मदद के बिना। जो बातें साफ़ नहीं थीं, उनके बारे में आपसे पूछा जाएगा।",
};

// What the page shows for each answer the server can give.
export const ERROR_TEXT = {
  over_60_minutes: S.errorOver60,
  over_60_minutes_or_changed: S.errorOver60,
  daily_minutes_limit: S.errorDaily,
  unsupported_format: S.wrongFormat,
  part_not_uploaded: S.resendOrRemoveSome,
  file_needed: null, // asks for the same file again, see screens.js
};

export function errorText(code) {
  return ERROR_TEXT[code] ?? S.errorGeneric;
}
