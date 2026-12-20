// Every word the cook sees, in one place so it can be reviewed. Plain English.
// A test checks that no string has a double space, an em dash or Devanagari.

export const S = {
  appName: "Andaaz Se",

  gateTitle: "Set up your utensils first",
  gateBody: "Before you record, set up the utensils you cook and measure with.",
  gateButton: "Set up utensils",
  gateCheckFailed: "Could not check. Check your internet and try again.",
  // DEV-ONLY-BEGIN
  devSkip: "Skip for now (development only)",
  // DEV-ONLY-END

  // ---- Utensil setup (S12a). English approved by the user, 2026-12-20. ----
  kitchenTitle: "Your utensils",
  kitchenLocked: "Your utensils cannot be opened on this phone.",
  kitchenError: "That did not work. Check your internet and try again.",
  groupMeasuresWith: "Measure with",
  groupCooksIn: "Cook in",
  groupOthers: "Other",
  kindNames: {
    katori: "Katori", chammach: "Spoon (chammach)", glass: "Glass", karchi: "Ladle (karchi)", cup: "Cup",
    kadai: "Kadai", tawa: "Tawa", pan: "Pan", cooker: "Pressure cooker", patila: "Pot (patila)",
    plate: "Plate", bowl: "Bowl", other: "Other",
  },
  whatIsThis: "What is this?",
  whatDoYouCallIt: "What do you call it? (optional)",
  namePlaceholder: "For example: badi katori",
  takePhoto: "Take a photo",
  save: "Save",
  addUtensil: "Add a utensil",
  remove: "Remove",
  change: "Change",
  sizeUnknown: "Size not known",
  sizeApproximate: (low, high) => `Approximate: about ${low} to ${high} ml`,
  sizeSaid: (low, high) => `You said: about ${low} to ${high} ml`,
  // AR measuring
  arLoading: "Getting the camera tool ready.",
  arStart: "Start the camera",
  arTeach: "Put the utensil empty on a cloth or wooden table. Hold the phone at a slant, fit the rim between the two lines, then move the phone slowly straight back.",
  arFailed: "Measuring did not work on this phone.",
  arNotMeasured: "Could not measure it. Try again.",
  arWidthUnknown: "The shape was seen, but not the width. Try again, moving back further.",
  arHints: {
    needs_cloth: "Put a cloth under it",
    hold_still: "Hold still",
    tilt_a_little: "Tilt a little",
    from_above: "A bit from above",
    glare: "Too much shine. Turn a little",
    show_the_rim: "Show the whole rim",
    a_bit_back: "A bit back",
    closer: "Come closer",
    to_the_lines: "Bring it to the middle",
    move_back: "Now move back slowly",
    move_back_more: "A little further back",
  },
  measureIt: "Measure",
  weighOne: "Weigh once",
  weighHelp: "Fill it level to the top with one food, then weigh it. This counts for that food only.",
  weighFood: "What is in it?",
  weighGrams: "How many grams?",
  weighedLine: (food, grams) => `${food}: ${grams} g, level`,
  myWords: "My words",
  wordSaid: "I say",
  wordMeans: "It means",
  forget: "Forget",
  rememberedNames: "Names remembered",
  linkState: { automatic: "Automatic", confirmed_earlier: "You said so before", confirmed: "You said so", ask: "Will ask each time" },
  setupDone: "Done",
  addOneFirst: "Add at least one utensil first",

  // The home page's upload area (SUI, the user's wording, 2026-12-20)
  homeRecord: "Recording while you cook? Record in parts",
  uploadAreaTitle: "Upload her recipe",
  uploadFormats: "Video or voice note: MP4, MOV, M4A, MP3, Ogg, WebM or WAV. Up to 60 minutes.",
  uploadPartsNote: "In parts: send them in the order she cooked. The app numbers them.",
  dropHere: "Choose a file, or drop it here.",
  notConnected: "Upload is not connected yet. This copy of the site has no server address, so nothing can be sent from it.",

  questionsTitle: "Before we start",
  questionEdited: "Is this recording edited?",
  yes: "Yes",
  no: "No",
  questionPeople: "How many people is it for?",
  optional: "Optional",
  next: "Next",
  back: "Back",
  tryAgain: "Try again",

  record: "Record",
  nextPart: "Next part",
  finish: "Finish",
  partNow: (n) => `Part ${n}`,
  timeLeft: "Time left in this part",
  timeOver: "Time is up",
  cueOneMinute: "1 minute left. Finish this step.",
  cueSoftCap: "Stop here and end this part.",
  cueAutoNext: "This part got too long. Starting the next part.",
  recordingStopped: "Recording stopped. What you recorded so far is kept.",
  cameraDenied: "Please allow the camera and microphone.",
  cameraMissing: "This phone cannot record.",

  partSent: (n) => `Part ${n} sent`,
  partSending: (n) => `Sending part ${n}`,
  partWaiting: (n) => `Part ${n} is waiting its turn`,
  partNotSent: (n) => `Part ${n} was not sent`,
  resendOrRemove: (n) => `Part ${n} was not sent. Send it again or remove it first.`,
  resendOrRemoveSome: "A part was not sent. Send it again or remove it first.",
  partStarted: (n) => `Part ${n} started`,
  resend: "Send again",
  keep: "Keep",
  discardPart: (n) =>
    `Part ${n} has not been sent yet. If you remove it, this recording is lost. Parts already sent stay safe. A removed part cannot come back.`,
  removeAll: "Remove the whole recording",
  discardAllTitle: "Remove the whole recording?",
  discardAllBody: "Every part of this recording and everything made from it will be deleted. This cannot be undone.",
  discardFailed: "Could not remove it. Check your internet and try again.",
  sending: "Sending...",
  stillWorking: "Your recording is being worked on. Check back in a little while.",
  tapFinish: `Everything is sent. Now tap "Finish".`,
  finishedSending: "Your recording has been sent.",

  resumeTitle: (minutes) => `You have an unfinished recording (${minutes} minutes)`,
  resumeContinue: "Continue",
  resumeFinish: "Finish with this",

  uploadAllAtOnce: "Upload all at once",
  uploadInParts: "Upload in parts, in order",
  addPart: (n) => `Add part ${n}`,
  pickFile: "Choose a file",
  discardLast: "Remove the last part",
  olderThan: (n) => `This part looks older than part ${n}.`,
  tooLong: (minutes) =>
    `This recording is ${minutes} minutes. A recipe can be at most 60 minutes.`,
  wrongFormat: "This file cannot be used. Choose MP4, MOV, M4A, MP3, Ogg, WebM or WAV.",
  pickSameFile: (name) => `Choose the same file again (${name})`,
  notSameFile: "This is not the same file. Choose the file you chose before.",

  lowSpace: "This phone is low on space. The recording may be cut short. Free up some space first.",
  recordAnyway: "Record anyway",
  spaceRanOut: "The phone ran out of space. What you recorded so far is kept.",

  errorOver60: "This recipe would be longer than 60 minutes.",
  errorDaily: "Today's limit is used up. Try again tomorrow.",
  errorGeneric: "Could not send.",

  // The model notice. Shown before recording or uploading whenever the site is built with a model on.
  // The sentence is the one the user approved on 2026-12-20 (docs/english-plan.md, section 1a). Never remove it.
  modelNotice:
    "To understand this recipe, your spoken and typed words (as text) may be sent to Groq, a service outside AWS Sydney. Your voice and video are never sent.",

  // After Finish. English approved by the user, 2026-12-20.
  workingOnParts: "Working on the parts.",
  makingRecipe: "Making the recipe. This can take a few minutes. You can close this page.",
  waitingForServer: "Starting work on your recording.",
  recipeReady: "The first version of your recipe is ready.",
  // The review screen
  reviewRecipe: "Check and publish",
  reviewTitle: "Check your recipe",
  questionsTitle: "Questions",
  tipsTitle: "Cook's tips",
  settledTitle: "Settled by your answers",
  notConfirmedTitle: "Not confirmed (kept in your words, without grams)",
  notUnderstoodTitle: "We didn't understand",
  namesTitle: "What are these in English?",
  englishFor: (word) => `English for "${word}"`,
  englishTitle: "English title (optional)",
  saveTitle: "Save title",
  typeAnswer: "Or type your answer",
  sendAnswer: "Send",
  skipQuestion: "Skip",
  youAnswered: (text) => `You answered: ${text}`,
  youSkipped: "You skipped this.",
  ourGuess: (text) => `Our guess (please check): ${text}`,
  answersGoingIn: "Putting your answer into the recipe.",
  answerFirst: (n) => (n === 1 ? "Answer 1 more question to publish." : `Answer ${n} more questions to publish.`),
  publish: "Publish",
  publishing: "Publishing.",
  publishRefused: "Not published yet:",
  publishedTitle: "Your recipe is published.",
  openRecipe: "Open the recipe",
  partFailed: (n) => `Part ${n} could not be processed.`,
  retriesLeft: (n) => (n === 1 ? "1 more try is possible" : `${n} more tries are possible`),
  retryPart: "Try this part again",
  leaveOut: "Go on without it",
  leaveOutNote: "The recipe will not include this part.",
  runFailed: "The recipe could not be made. Your recording is safe.",
  noSpeech: (n) => `No speech was found in part ${n}.`,
  rulesOnlyNote:
    "This time the recipe was read with rules only, without a model's help. We will ask you about anything that was unclear.",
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
