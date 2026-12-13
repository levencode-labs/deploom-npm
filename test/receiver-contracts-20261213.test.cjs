'use strict'
const {test} = require('node:test')

test('public release contracts bind exact training versions, archived fields and negative controls', () => {
  require('../fixtures/receiving-contracts-20261213/check.cjs')
})
