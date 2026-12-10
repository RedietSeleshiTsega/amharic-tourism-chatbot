
function createTourismSurvey() {

  // 1. CREATE THE FORM
  const form = FormApp.create(
    "የኢትዮጵያ ቱሪዝም ቻትቦት — Ethiopian Tourism Chatbot Survey"
  );

  form.setDescription(
    "ይህ ቅጽ በአዲስ አበባ ሳይንስና ቴክኖሎጂ ዩኒቨርሲቲ (AASTU) የNLP ኮርስ ፕሮጀክት አካል የሆነ የአማርኛ ቱሪዝም ቻትቦት ለመገንባት የተዘጋጀ ነው።\n\n" +
    "ስም፣ ስልክ ቁጥር፣ ኢሜይል ወይም ሌላ የግል መረጃ አያስገቡ። የሚሰጡን መረጃዎች ለትምህርታዊ ዓላማ ብቻ የሚውሉ ሲሆን፣ የግል መረጃ ከተወገደባቸው በኋላ በይፋዊ GitHub ማከማቻ ላይ ሊጋሩ ይችላሉ። መሳተፍ በፈቃደኝነት ነው።\n\n" +
    "This survey collects natural-language questions for an Amharic tourism chatbot developed as part of an NLP course project at AASTU. Please do not include personal information. De-identified questions may be shared publicly on GitHub for academic purposes. Participation is voluntary.\n\n" +
    "Estimated completion time: 8–12 minutes."
  );

  // 2. FORM SETTINGS
  form.setCollectEmail(false);
  form.setLimitOneResponsePerUser(false);
  form.setAllowResponseEdits(false);
  form.setShuffleQuestions(false);
  form.setProgressBar(true);
  form.setPublishingSummary(false);
  form.setConfirmationMessage(
    "እናመሰግናለን! Thank you for your time."
  );

  // 3. CONSENT
  const consent = form.addMultipleChoiceItem();

  consent.setTitle(
    "ከላይ የተገለጸውን አንብቤ ለመሳተፍ እስማማለሁ። / I agree to participate."
  ).setRequired(true);

  // 4. BACKGROUND INFORMATION
  const background = form.addPageBreakItem()
    .setTitle("ክፍል 1፡ አጠቃላይ መረጃ / Background")
    .setHelpText(
      "እነዚህን ጥያቄዎች መመለስ ግዴታ አይደለም። All questions in this section are optional."
    );

  consent.setChoices([
    consent.createChoice(
      "እስማማለሁ / I agree",
      background
    ),
    consent.createChoice(
      "አልስማማም / I do not agree",
      FormApp.PageNavigationType.SUBMIT
    )
  ]);

  form.addMultipleChoiceItem()
    .setTitle("የመጀመሪያ ቋንቋዎ / First language")
    .setChoiceValues([
      "አማርኛ / Amharic",
      "Afaan Oromoo",
      "ትግርኛ / Tigrinya",
      "Somali",
      "Afar",
      "Sidama",
      "Wolaytta",
      "Gurage",
      "መመለስ አልፈልግም / Prefer not to say"
    ])
    .showOtherOption(true)
    .setRequired(false);

  form.addMultipleChoiceItem()
    .setTitle("ያደጉበት አካባቢ / Region you grew up in")
    .setChoiceValues([
      "Addis Ababa",
      "Amhara",
      "Oromia",
      "Tigray",
      "Afar",
      "Somali",
      "Harari",
      "Gambela",
      "Benishangul-Gumuz",
      "Sidama",
      "South Ethiopia",
      "Central Ethiopia",
      "Southwest Ethiopia",
      "Dire Dawa",
      "Outside Ethiopia",
      "Prefer not to say"
    ])
    .showOtherOption(true)
    .setRequired(false);

  form.addMultipleChoiceItem()
    .setTitle(
      "አማርኛን ምን ያህል ይጠቀማሉ? / How frequently do you use Amharic?"
    )
    .setChoiceValues([
      "በየቀኑ / Daily",
      "ብዙ ጊዜ / Frequently",
      "አልፎ አልፎ / Occasionally",
      "እምብዛም / Rarely",
      "Prefer not to say"
    ])
    .setRequired(false);

  // 5. NATURAL QUESTIONS
  form.addPageBreakItem()
    .setTitle("ክፍል 2፡ ነፃ ጥያቄዎች / Natural Questions")
    .setHelpText(
      "ኢትዮጵያ ውስጥ ለመጎብኘት ወይም ለመዝናናት ጉዞ ማድረግ እንደፈለጉ ያስቡ። ስለ ጉዞዎ መረጃ ለማግኘት ቻትቦት ቢጠቀሙ፣ ምን ምን ጥያቄዎችን ይጠይቁታል?\n\n" +
      "Imagine that you are planning a trip within Ethiopia. Write questions you would naturally ask a tourism chatbot in Amharic. Do not include personal information."
    );

  for (let i = 1; i <= 3; i++) {
    form.addTextItem()
      .setTitle("ነፃ ጥያቄ " + i + " / Open Question " + i)
      .setRequired(i <= 2);
  }

  // 6. SCENARIO-BASED QUESTIONS
  const instructions =
    "ለእያንዳንዱ ሁኔታ፣ ቻትቦቱን እንዴት እንደሚጠይቁት በራስዎ አገላለጽ ይጻፉ። የፊደል ስህተት ችግር የለውም። ከተቻለ ሁለት የተለያዩ አጠያየቆች ይጻፉ።\n\n" +
    "For each situation, write how you would naturally ask the chatbot in Amharic. Do not answer the question yourself. Spelling mistakes are acceptable. A second phrasing is optional.";

  const scenarios = [
    {
      id: "01",
      intent: "historical_information",
      prompt: "የላሊበላ ውቅር አብያተ ክርስቲያናትን ታሪክ ማወቅ ይፈልጋሉ።"
    },
    {
      id: "02",
      intent: "transportation",
      prompt: "ከአዲስ አበባ ወደ ላሊበላ ለመሄድ ስላሉት የመጓጓዣ አማራጮች ማወቅ ይፈልጋሉ።"
    },
    {
      id: "03",
      intent: "tourist_attractions",
      prompt: "ሐረር ከተማን ለመጎብኘት አስበዋል። በከተማዋ ውስጥ ምን ምን ቦታዎችን መጎብኘት እንደሚችሉ ማወቅ ይፈልጋሉ።"
    },
    {
      id: "04",
      intent: "best_time_to_visit",
      prompt: "የባሌ ተራሮች ብሔራዊ ፓርክን ለመጎብኘት ተስማሚውን የዓመት ወቅት ማወቅ ይፈልጋሉ።"
    },
    {
      id: "05",
      intent: "travel_safety",
      prompt: "ወደ ዳናክል በረሃ ለመጓዝ አስበዋል። ከመጓዝዎ በፊት ስለጉዞው ደህንነት ማወቅ ይፈልጋሉ።"
    },
    {
      id: "06",
      intent: "festival_information",
      prompt: "የጥምቀት በዓልን ለመታደም የሚመች ቦታና ጊዜ ማወቅ ይፈልጋሉ።"
    },
    {
      id: "07",
      intent: "cultural_information",
      prompt: "ስለ መስቀል በዓል አከባበርና ባህላዊ ትርጉሙ ማወቅ ይፈልጋሉ።"
    },
    {
      id: "08",
      intent: "accommodation",
      prompt: "ሐዋሳ ውስጥ ለማረፍ ተመጣጣኝ ዋጋ ያለው ሆቴል እንዲጠቆምዎ ይፈልጋሉ።"
    },
    {
      id: "09",
      intent: "tourist_activities",
      prompt: "አርባ ምንጭ ሲሄዱ በሐይቆች ላይ ስላሉ የመዝናኛ እንቅስቃሴዎች ማወቅ ይፈልጋሉ።"
    },
    {
      id: "10",
      intent: "entrance_fee",
      prompt: "የቱሪስት መስህብ ቦታን ለመጎብኘት የሚያስፈልገውን የመግቢያ ክፍያ ማወቅ ይፈልጋሉ።"
    },
    {
      id: "11",
      intent: "visa_information",
      prompt: "የውጭ አገር ጓደኛዎ ኢትዮጵያን ለመጎብኘት ቪዛ ስለማግኘት መረጃ ይፈልጋል።"
    },
    {
      id: "12",
      intent: "traditional_food",
      prompt: "ቱሪስቶች ሊቀምሷቸው የሚገቡ የኢትዮጵያ ባህላዊ ምግቦችን ማወቅ ይፈልጋሉ።"
    },
    {
      id: "13",
      intent: "destination_recommendation",
      prompt: "ከቤተሰብዎ ጋር ለመዝናናት ጉዞ ማድረግ ፈልገዋል፤ የት እንደሚሄዱ ግን አልወሰኑም። ቻትቦቱ ቦታ እንዲጠቁምዎ ይፈልጋሉ።"
    },
    {
      id: "14",
      intent: "itinerary_planning",
      prompt: "ጎንደር ውስጥ ለሁለት ቀናት ለመቆየት አስበዋል። በእነዚህ ቀናት ምን ምን ማድረግ እንደሚችሉ የጉዞ እቅድ እንዲያዘጋጅልዎ ይፈልጋሉ።"
    },
    {
      id: "15",
      intent: "opening_hours",
      prompt: "አዲስ አበባ ውስጥ የሚገኙ ሙዚየሞችን እና የሚከፈቱበትን ሰዓት ማወቅ ይፈልጋሉ።"
    }
  ];

  // Divide scenarios into three manageable pages.
  for (let i = 0; i < scenarios.length; i++) {

    if (i % 5 === 0) {
      form.addPageBreakItem()
        .setTitle(
          "ክፍል 3፡ ሁኔታዎች / Scenarios (" +
          (i + 1) + "–" + (i + 5) + ")"
        )
        .setHelpText(instructions);
    }

    const scenario = scenarios[i];

    form.addSectionHeaderItem()
      .setTitle("ሁኔታ " + scenario.id)
      .setHelpText(scenario.prompt);

    form.addTextItem()
      .setTitle(
        "Q" + scenario.id + "_A — አጠያየቅ 1"
      )
      .setHelpText("ቻትቦቱን ምን ይጠይቁታል?")
      .setRequired(true);

    form.addTextItem()
      .setTitle(
        "Q" + scenario.id +
        "_B — አጠያየቅ 2 (አማራጭ)"
      )
      .setHelpText(
        "ተመሳሳዩን ጥያቄ በሌላ መንገድ ይጻፉ።"
      )
      .setRequired(false);
  }

  // 7. CONVERSATIONAL FOLLOW-UP QUESTIONS
  form.addPageBreakItem()
    .setTitle(
      "ክፍል 4፡ ተጨማሪ ጥያቄዎች / Conversational Questions"
    )
    .setHelpText(
      "These questions are optional. Imagine you are continuing a conversation with the chatbot."
    );

  const followups = [
    {
      id: "16",
      intent: "travel_budget",
      prompt: "ቻትቦቱ ላሊበላን እንዲጎበኙ መክሮዎታል። አሁን ስለጉዞው ወጪ ተጨማሪ መረጃ ይፈልጋሉ። ቻትቦቱን ምን ይጠይቁታል?"
    },
    {
      id: "17",
      intent: "alternative_recommendation",
      prompt: "ቻትቦቱ ባህር ዳር ውስጥ አንድ ሆቴል ጠቁሞዎታል። ሆቴሉ ውድ ስለሆነ ሌላ አማራጭ ይፈልጋሉ። ቻትቦቱን ምን ይጠይቁታል?"
    }
  ];

  followups.forEach(function(item) {
    form.addTextItem()
      .setTitle("Q" + item.id + " — " + item.prompt)
      .setRequired(false);
  });

  // 8. CREATE GOOGLE SHEETS RESPONSE FILE
  const spreadsheet = SpreadsheetApp.create(
    "Ethiopian Tourism NLP — Survey Responses"
  );

  form.setDestination(
    FormApp.DestinationType.SPREADSHEET,
    spreadsheet.getId()
  );

  // 9. CREATE INTENT MAPPING SHEET
  const mapping = spreadsheet.getSheets()[0];
  mapping.setName("Intent Mapping");

  const rows = [
    ["Question ID", "Suggested Intent", "Scenario"]
  ];

  scenarios.forEach(function(item) {
    rows.push([
      "Q" + item.id,
      item.intent,
      item.prompt
    ]);
  });

  followups.forEach(function(item) {
    rows.push([
      "Q" + item.id,
      item.intent,
      item.prompt
    ]);
  });

  rows.push(["Open Questions", "Manual annotation", "Natural questions"]);
  rows.push(["Manual", "greeting", "Greeting"]);
  rows.push(["Manual", "gratitude", "Gratitude"]);
  rows.push(["Manual", "out_of_scope", "Unsupported questions"]);

  mapping.getRange(1, 1, rows.length, 3)
    .setValues(rows);

  mapping.getRange(1, 1, 1, 3)
    .setFontWeight("bold")
    .setBackground("#1F4E78")
    .setFontColor("#FFFFFF");

  mapping.setFrozenRows(1);
  mapping.setColumnWidth(1, 160);
  mapping.setColumnWidth(2, 260);
  mapping.setColumnWidth(3, 600);
  mapping.getDataRange().setWrap(true);

  // 10. DATA COLLECTION DOCUMENTATION
  const documentation = spreadsheet.insertSheet(
    "Data Collection"
  );

  const metadata = [
    ["Field", "Value"],
    ["Project", "Project 15: Ethiopian Tourism Chatbot"],
    ["Institution", "AASTU"],
    ["Course", "Natural Language Processing"],
    ["Language", "Amharic"],
    ["Data Source", "Self-collected survey questions"],
    ["Method", "Google Forms"],
    ["Collection Start", new Date()],
    ["Collection End", "To be recorded"],
    ["Target Respondents", "30–40"],
    ["Consent", "Required informed consent"],
    ["Email Collection", "Disabled"],
    ["Privacy", "Remove personal identifiers before publishing"],
    ["Annotation", "Review suggested labels manually"],
    ["Non-consent", "Exclude all responses without agreement"],
    ["Form Edit URL", form.getEditUrl()],
    ["Respondent URL", form.getPublishedUrl()]
  ];

  documentation.getRange(1, 1, metadata.length, 2)
    .setValues(metadata);

  documentation.getRange(1, 1, 1, 2)
    .setFontWeight("bold")
    .setBackground("#1F4E78")
    .setFontColor("#FFFFFF");

  documentation.setFrozenRows(1);
  documentation.setColumnWidth(1, 200);
  documentation.setColumnWidth(2, 600);
  documentation.getDataRange().setWrap(true);

  // 11. PUBLISH THE FORM
  if (form.supportsAdvancedResponderPermissions()) {
    form.setPublished(true);
  } else {
    form.setAcceptingResponses(true);
  }

  // 12. DISPLAY ALL LINKS
  Logger.log("====================================");
  Logger.log("SURVEY CREATED SUCCESSFULLY");
  Logger.log("====================================");
  Logger.log("EDIT FORM: " + form.getEditUrl());
  Logger.log("SHARE WITH RESPONDENTS: " + form.getPublishedUrl());
  Logger.log("RESPONSE SPREADSHEET: " + spreadsheet.getUrl());
  Logger.log("====================================");
}

function createTourismSurvey() {

  // 1. CREATE THE FORM
  const form = FormApp.create(
    "የኢትዮጵያ ቱሪዝም ቻትቦት — Ethiopian Tourism Chatbot Survey"
  );

  form.setDescription(
    "ይህ ቅጽ በአዲስ አበባ ሳይንስና ቴክኖሎጂ ዩኒቨርሲቲ (AASTU) የNLP ኮርስ ፕሮጀክት አካል የሆነ የአማርኛ ቱሪዝም ቻትቦት ለመገንባት የተዘጋጀ ነው።\n\n" +
    "ስም፣ ስልክ ቁጥር፣ ኢሜይል ወይም ሌላ የግል መረጃ አያስገቡ። የሚሰጡን መረጃዎች ለትምህርታዊ ዓላማ ብቻ የሚውሉ ሲሆን፣ የግል መረጃ ከተወገደባቸው በኋላ በይፋዊ GitHub ማከማቻ ላይ ሊጋሩ ይችላሉ። መሳተፍ በፈቃደኝነት ነው።\n\n" +
    "This survey collects natural-language questions for an Amharic tourism chatbot developed as part of an NLP course project at AASTU. Please do not include personal information. De-identified questions may be shared publicly on GitHub for academic purposes. Participation is voluntary.\n\n" +
    "Estimated completion time: 8–12 minutes."
  );

  // 2. FORM SETTINGS
  form.setCollectEmail(false);
  form.setLimitOneResponsePerUser(false);
  form.setAllowResponseEdits(false);
  form.setShuffleQuestions(false);
  form.setProgressBar(true);
  form.setPublishingSummary(false);
  form.setConfirmationMessage(
    "እናመሰግናለን! Thank you for your time."
  );

  // 3. CONSENT
  const consent = form.addMultipleChoiceItem();

  consent.setTitle(
    "ከላይ የተገለጸውን አንብቤ ለመሳተፍ እስማማለሁ። / I agree to participate."
  ).setRequired(true);

  // 4. BACKGROUND INFORMATION
  const background = form.addPageBreakItem()
    .setTitle("ክፍል 1፡ አጠቃላይ መረጃ / Background")
    .setHelpText(
      "እነዚህን ጥያቄዎች መመለስ ግዴታ አይደለም። All questions in this section are optional."
    );

  consent.setChoices([
    consent.createChoice(
      "እስማማለሁ / I agree",
      background
    ),
    consent.createChoice(
      "አልስማማም / I do not agree",
      FormApp.PageNavigationType.SUBMIT
    )
  ]);

  form.addMultipleChoiceItem()
    .setTitle("የመጀመሪያ ቋንቋዎ / First language")
    .setChoiceValues([
      "አማርኛ / Amharic",
      "Afaan Oromoo",
      "ትግርኛ / Tigrinya",
      "Somali",
      "Afar",
      "Sidama",
      "Wolaytta",
      "Gurage",
      "መመለስ አልፈልግም / Prefer not to say"
    ])
    .showOtherOption(true)
    .setRequired(false);

  form.addMultipleChoiceItem()
    .setTitle("ያደጉበት አካባቢ / Region you grew up in")
    .setChoiceValues([
      "Addis Ababa",
      "Amhara",
      "Oromia",
      "Tigray",
      "Afar",
      "Somali",
      "Harari",
      "Gambela",
      "Benishangul-Gumuz",
      "Sidama",
      "South Ethiopia",
      "Central Ethiopia",
      "Southwest Ethiopia",
      "Dire Dawa",
      "Outside Ethiopia",
      "Prefer not to say"
    ])
    .showOtherOption(true)
    .setRequired(false);

  form.addMultipleChoiceItem()
    .setTitle(
      "አማርኛን ምን ያህል ይጠቀማሉ? / How frequently do you use Amharic?"
    )
    .setChoiceValues([
      "በየቀኑ / Daily",
      "ብዙ ጊዜ / Frequently",
      "አልፎ አልፎ / Occasionally",
      "እምብዛም / Rarely",
      "Prefer not to say"
    ])
    .setRequired(false);

  // 5. NATURAL QUESTIONS
  form.addPageBreakItem()
    .setTitle("ክፍል 2፡ ነፃ ጥያቄዎች / Natural Questions")
    .setHelpText(
      "ኢትዮጵያ ውስጥ ለመጎብኘት ወይም ለመዝናናት ጉዞ ማድረግ እንደፈለጉ ያስቡ። ስለ ጉዞዎ መረጃ ለማግኘት ቻትቦት ቢጠቀሙ፣ ምን ምን ጥያቄዎችን ይጠይቁታል?\n\n" +
      "Imagine that you are planning a trip within Ethiopia. Write questions you would naturally ask a tourism chatbot in Amharic. Do not include personal information."
    );

  for (let i = 1; i <= 3; i++) {
    form.addTextItem()
      .setTitle("ነፃ ጥያቄ " + i + " / Open Question " + i)
      .setRequired(i <= 2);
  }

  // 6. SCENARIO-BASED QUESTIONS
  const instructions =
    "ለእያንዳንዱ ሁኔታ፣ ቻትቦቱን እንዴት እንደሚጠይቁት በራስዎ አገላለጽ ይጻፉ። የፊደል ስህተት ችግር የለውም። ከተቻለ ሁለት የተለያዩ አጠያየቆች ይጻፉ።\n\n" +
    "For each situation, write how you would naturally ask the chatbot in Amharic. Do not answer the question yourself. Spelling mistakes are acceptable. A second phrasing is optional.";

  const scenarios = [
    {
      id: "01",
      intent: "historical_information",
      prompt: "የላሊበላ ውቅር አብያተ ክርስቲያናትን ታሪክ ማወቅ ይፈልጋሉ።"
    },
    {
      id: "02",
      intent: "transportation",
      prompt: "ከአዲስ አበባ ወደ ላሊበላ ለመሄድ ስላሉት የመጓጓዣ አማራጮች ማወቅ ይፈልጋሉ።"
    },
    {
      id: "03",
      intent: "tourist_attractions",
      prompt: "ሐረር ከተማን ለመጎብኘት አስበዋል። በከተማዋ ውስጥ ምን ምን ቦታዎችን መጎብኘት እንደሚችሉ ማወቅ ይፈልጋሉ።"
    },
    {
      id: "04",
      intent: "best_time_to_visit",
      prompt: "የባሌ ተራሮች ብሔራዊ ፓርክን ለመጎብኘት ተስማሚውን የዓመት ወቅት ማወቅ ይፈልጋሉ።"
    },
    {
      id: "05",
      intent: "travel_safety",
      prompt: "ወደ ዳናክል በረሃ ለመጓዝ አስበዋል። ከመጓዝዎ በፊት ስለጉዞው ደህንነት ማወቅ ይፈልጋሉ።"
    },
    {
      id: "06",
      intent: "festival_information",
      prompt: "የጥምቀት በዓልን ለመታደም የሚመች ቦታና ጊዜ ማወቅ ይፈልጋሉ።"
    },
    {
      id: "07",
      intent: "cultural_information",
      prompt: "ስለ መስቀል በዓል አከባበርና ባህላዊ ትርጉሙ ማወቅ ይፈልጋሉ።"
    },
    {
      id: "08",
      intent: "accommodation",
      prompt: "ሐዋሳ ውስጥ ለማረፍ ተመጣጣኝ ዋጋ ያለው ሆቴል እንዲጠቆምዎ ይፈልጋሉ።"
    },
    {
      id: "09",
      intent: "tourist_activities",
      prompt: "አርባ ምንጭ ሲሄዱ በሐይቆች ላይ ስላሉ የመዝናኛ እንቅስቃሴዎች ማወቅ ይፈልጋሉ።"
    },
    {
      id: "10",
      intent: "entrance_fee",
      prompt: "የቱሪስት መስህብ ቦታን ለመጎብኘት የሚያስፈልገውን የመግቢያ ክፍያ ማወቅ ይፈልጋሉ።"
    },
    {
      id: "11",
      intent: "visa_information",
      prompt: "የውጭ አገር ጓደኛዎ ኢትዮጵያን ለመጎብኘት ቪዛ ስለማግኘት መረጃ ይፈልጋል።"
    },
    {
      id: "12",
      intent: "traditional_food",
      prompt: "ቱሪስቶች ሊቀምሷቸው የሚገቡ የኢትዮጵያ ባህላዊ ምግቦችን ማወቅ ይፈልጋሉ።"
    },
    {
      id: "13",
      intent: "destination_recommendation",
      prompt: "ከቤተሰብዎ ጋር ለመዝናናት ጉዞ ማድረግ ፈልገዋል፤ የት እንደሚሄዱ ግን አልወሰኑም። ቻትቦቱ ቦታ እንዲጠቁምዎ ይፈልጋሉ።"
    },
    {
      id: "14",
      intent: "itinerary_planning",
      prompt: "ጎንደር ውስጥ ለሁለት ቀናት ለመቆየት አስበዋል። በእነዚህ ቀናት ምን ምን ማድረግ እንደሚችሉ የጉዞ እቅድ እንዲያዘጋጅልዎ ይፈልጋሉ።"
    },
    {
      id: "15",
      intent: "opening_hours",
      prompt: "አዲስ አበባ ውስጥ የሚገኙ ሙዚየሞችን እና የሚከፈቱበትን ሰዓት ማወቅ ይፈልጋሉ።"
    }
  ];

  // Divide scenarios into three manageable pages.
  for (let i = 0; i < scenarios.length; i++) {

    if (i % 5 === 0) {
      form.addPageBreakItem()
        .setTitle(
          "ክፍል 3፡ ሁኔታዎች / Scenarios (" +
          (i + 1) + "–" + (i + 5) + ")"
        )
        .setHelpText(instructions);
    }

    const scenario = scenarios[i];

    form.addSectionHeaderItem()
      .setTitle("ሁኔታ " + scenario.id)
      .setHelpText(scenario.prompt);

    form.addTextItem()
      .setTitle(
        "Q" + scenario.id + "_A — አጠያየቅ 1"
      )
      .setHelpText("ቻትቦቱን ምን ይጠይቁታል?")
      .setRequired(true);

    form.addTextItem()
      .setTitle(
        "Q" + scenario.id +
        "_B — አጠያየቅ 2 (አማራጭ)"
      )
      .setHelpText(
        "ተመሳሳዩን ጥያቄ በሌላ መንገድ ይጻፉ።"
      )
      .setRequired(false);
  }

  // 7. CONVERSATIONAL FOLLOW-UP QUESTIONS
  form.addPageBreakItem()
    .setTitle(
      "ክፍል 4፡ ተጨማሪ ጥያቄዎች / Conversational Questions"
    )
    .setHelpText(
      "These questions are optional. Imagine you are continuing a conversation with the chatbot."
    );

  const followups = [
    {
      id: "16",
      intent: "travel_budget",
      prompt: "ቻትቦቱ ላሊበላን እንዲጎበኙ መክሮዎታል። አሁን ስለጉዞው ወጪ ተጨማሪ መረጃ ይፈልጋሉ። ቻትቦቱን ምን ይጠይቁታል?"
    },
    {
      id: "17",
      intent: "alternative_recommendation",
      prompt: "ቻትቦቱ ባህር ዳር ውስጥ አንድ ሆቴል ጠቁሞዎታል። ሆቴሉ ውድ ስለሆነ ሌላ አማራጭ ይፈልጋሉ። ቻትቦቱን ምን ይጠይቁታል?"
    }
  ];

  followups.forEach(function(item) {
    form.addTextItem()
      .setTitle("Q" + item.id + " — " + item.prompt)
      .setRequired(false);
  });

  // 8. CREATE GOOGLE SHEETS RESPONSE FILE
  const spreadsheet = SpreadsheetApp.create(
    "Ethiopian Tourism NLP — Survey Responses"
  );

  form.setDestination(
    FormApp.DestinationType.SPREADSHEET,
    spreadsheet.getId()
  );

  // 9. CREATE INTENT MAPPING SHEET
  const mapping = spreadsheet.getSheets()[0];
  mapping.setName("Intent Mapping");

  const rows = [
    ["Question ID", "Suggested Intent", "Scenario"]
  ];

  scenarios.forEach(function(item) {
    rows.push([
      "Q" + item.id,
      item.intent,
      item.prompt
    ]);
  });

  followups.forEach(function(item) {
    rows.push([
      "Q" + item.id,
      item.intent,
      item.prompt
    ]);
  });

  rows.push(["Open Questions", "Manual annotation", "Natural questions"]);
  rows.push(["Manual", "greeting", "Greeting"]);
  rows.push(["Manual", "gratitude", "Gratitude"]);
  rows.push(["Manual", "out_of_scope", "Unsupported questions"]);

  mapping.getRange(1, 1, rows.length, 3)
    .setValues(rows);

  mapping.getRange(1, 1, 1, 3)
    .setFontWeight("bold")
    .setBackground("#1F4E78")
    .setFontColor("#FFFFFF");

  mapping.setFrozenRows(1);
  mapping.setColumnWidth(1, 160);
  mapping.setColumnWidth(2, 260);
  mapping.setColumnWidth(3, 600);
  mapping.getDataRange().setWrap(true);

  // 10. DATA COLLECTION DOCUMENTATION
  const documentation = spreadsheet.insertSheet(
    "Data Collection"
  );

  const metadata = [
    ["Field", "Value"],
    ["Project", "Project 15: Ethiopian Tourism Chatbot"],
    ["Institution", "AASTU"],
    ["Course", "Natural Language Processing"],
    ["Language", "Amharic"],
    ["Data Source", "Self-collected survey questions"],
    ["Method", "Google Forms"],
    ["Collection Start", new Date()],
    ["Collection End", "To be recorded"],
    ["Target Respondents", "30–40"],
    ["Consent", "Required informed consent"],
    ["Email Collection", "Disabled"],
    ["Privacy", "Remove personal identifiers before publishing"],
    ["Annotation", "Review suggested labels manually"],
    ["Non-consent", "Exclude all responses without agreement"],
    ["Form Edit URL", form.getEditUrl()],
    ["Respondent URL", form.getPublishedUrl()]
  ];

  documentation.getRange(1, 1, metadata.length, 2)
    .setValues(metadata);

  documentation.getRange(1, 1, 1, 2)
    .setFontWeight("bold")
    .setBackground("#1F4E78")
    .setFontColor("#FFFFFF");

  documentation.setFrozenRows(1);
  documentation.setColumnWidth(1, 200);
  documentation.setColumnWidth(2, 600);
  documentation.getDataRange().setWrap(true);

  // 11. PUBLISH THE FORM
  if (form.supportsAdvancedResponderPermissions()) {
    form.setPublished(true);
  } else {
    form.setAcceptingResponses(true);
  }

  // 12. DISPLAY ALL LINKS
  Logger.log("====================================");
  Logger.log("SURVEY CREATED SUCCESSFULLY");
  Logger.log("====================================");
  Logger.log("EDIT FORM: " + form.getEditUrl());
  Logger.log("SHARE WITH RESPONDENTS: " + form.getPublishedUrl());
  Logger.log("RESPONSE SPREADSHEET: " + spreadsheet.getUrl());
  Logger.log("====================================");
}
