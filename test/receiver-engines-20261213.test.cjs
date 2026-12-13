'use strict'
const { test } = require('node:test')

test('receiver engine metadata retains both exact endpoints and detects swapped release or lock evidence', () => {
  require('../fixtures/receiving-engines-20261213/check.cjs')
})
