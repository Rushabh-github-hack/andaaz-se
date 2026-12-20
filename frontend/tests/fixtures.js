// Backend-shaped recipe (design §12.2). Sentences are synthetic text for tests only.
export const recipeAI = {
  version: 'h1',
  organized_by: 'ai',
  language: 'hi_mixed',
  sentences: [
    { id: 'u1', start: 0.5, end: 3.0, text: 'नमस्ते, आज हम आलू मटर बनाएँगे', confidence: 0.9 },
    { id: 'u2', start: 3.4, end: 7.0, text: 'अब इसमें थोड़ा सा घी डालिए', confidence: 0.91 },
    { id: 'u3', start: 7.5, end: 12.0, text: 'आधा कप मटर और एक चम्मच नमक', confidence: 0.8 },
    { id: 'u4', start: 12.4, end: 15.9, text: 'धीमी आंच पर पकाइए', confidence: 0.85 },
    { id: 'u5', start: 16.0, end: 19.0, text: 'पानी मत डालना', confidence: 0.7 },
    { id: 'u6', start: 20.0, end: 22.0, text: 'गरम गरम परोसिए', confidence: 0.9 },
  ],
  ingredients: [
    {
      name_en: 'ghee', name_kind: 'translation', heard: 'घी', sentence: 'u2', step: 1,
      amount: { status: 'vague', reason: null, heard: 'थोड़ा सा', value: null, value_max: null, unit: null, size: null },
      check: [],
    },
    {
      name_en: 'peas', name_kind: 'translation', heard: 'मटर', sentence: 'u3', step: 1,
      amount: { status: 'stated', reason: null, heard: 'आधा कप', value: '1/2', value_max: null, unit: 'cup', size: null },
      check: [],
    },
    {
      name_en: null, name_kind: 'translation', heard: 'नमक', sentence: 'u3', step: 1,
      amount: { status: 'ambiguous', reason: 'misheard', heard: 'एक चम्मच', value: null, value_max: null, unit: null, size: null },
      check: ['misheard'],
    },
    {
      name_en: 'onion', name_kind: 'translation', heard: 'प्याज', sentence: 'u2', step: 1,
      amount: { status: 'not_stated', reason: 'none', heard: null, value: null, value_max: null, unit: null, size: null },
      check: [],
    },
    {
      name_en: 'cashew', name_kind: 'translation', heard: 'काजू', sentence: 'u3', step: 1,
      amount: { status: 'approximate', reason: null, heard: '10-12', value: '10', value_max: '12', unit: null, size: null },
      check: [],
    },
  ],
  steps: [
    {
      n: 1, sentences: ['u2', 'u3', 'u4', 'u5'], start: 3.4, end: 19.0,
      time: { status: 'not_stated' },
      heat: { status: 'stated', heard: 'धीमी आंच पर', sentence: 'u4' },
      done_when: { status: 'maybe_missed' },
    },
  ],
  tips: ['u6'],
  other: ['u1'],
  please_check: [{ sentence: 'u5', reason: 'negation' }],
};

export const recipeFallback = {
  version: 'h1',
  organized_by: 'code',
  language: 'en',
  sentences: [{ id: 'u1', start: 1, end: 2, text: 'Add the salt.', confidence: 0.95 }],
  ingredients: [],
  steps: [
    {
      n: 1, sentences: ['u1'], start: 1, end: 2,
      time: { status: 'not_stated' }, heat: { status: 'not_stated' }, done_when: { status: 'not_stated' },
    },
  ],
  tips: [],
  other: [],
  please_check: [],
};
