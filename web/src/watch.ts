/* "Show me a task", passed from the landing page to the Task page.
   Kept in memory and never in the address, so no link can sign anyone in. */
let asked = false;

export const askToWatch = () => { asked = true; };
export const askedToWatch = () => asked;
export const forgetWatch = () => { asked = false; };
