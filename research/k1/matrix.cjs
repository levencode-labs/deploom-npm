'use strict';
// Preserve the original replay command and module interface.
const matrix = require('../../fixtures/k1-profiles/matrix.cjs');
module.exports = matrix;
if (require.main === module) matrix.run();
