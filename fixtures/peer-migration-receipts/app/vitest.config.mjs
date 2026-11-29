export default {
  test: {
    include: ['app-case.mjs'],
    coverage: {enabled: true, provider: 'v8', include: ['add.mjs'], reporter: ['json-summary']},
  },
};
