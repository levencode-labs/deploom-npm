'use strict';
const { assert, arm, profileEvidence } = require('./common.cjs');

module.exports = async function check() {
  const before = arm('i18next-before'), after = arm('i18next-after');
  async function render(profile, repair, missing = false) {
    const React = profile.require('react');
    const { renderToStaticMarkup } = profile.require('react-dom/server');
    const { Trans, initReactI18next } = profile.require('react-i18next');
    const i18n = profile.require('i18next').createInstance();
    const key = repair ? 'Hello <strong>{{name}}</strong>' : 'Hello <1>{{name}}</1>';
    await i18n.use(initReactI18next).init({ lng: 'de', fallbackLng: false, keySeparator: false,
      nsSeparator: false, interpolation: { escapeValue: false }, react: { useSuspense: false },
      resources: { de: { translation: missing ? {} : { [key]: 'Hallo <strong>{{name}}</strong>' } } } });
    return renderToStaticMarkup(React.createElement(Trans, { i18n }, 'Hello ',
      React.createElement('strong', null, { name: 'Ada' })));
  }
  const baseline = await render(before, false);
  const held = await render(after, false);
  const fixed = await render(after, true);
  assert.equal(baseline, 'Hallo <strong>Ada</strong>');
  assert.equal(held, 'Hello <strong>Ada</strong>');
  assert.equal(fixed, baseline);
  assert.notEqual(await render(after, true, true), baseline, 'Missing locale resources must not look translated');
  return { package: 'react-i18next', from: '16.5.8', to: '17.0.13',
    profiles: profileEvidence(before, after), baseline, held, repair: fixed,
    negatives: ['old-generated-key-falls-back', 'missing-resource-falls-back'] };
};
