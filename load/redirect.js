// k6 entry point: TEST=load|stress|breakpoint|spike|soak (see lib.js). Run through scripts/load.sh.
import { run } from './lib.js';
export { options, setup } from './lib.js';
export default run;
