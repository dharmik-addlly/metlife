// Sample market answers for browser tests that start at Context approval.
module.exports = `s.context.clarifications.forEach((q,index)=>{
  const answers=[
    'Paid search and newsletter sign-up forms.',
    'Existing customers go to their assigned advisor. New prospects enter the consultation queue.',
    'Allow email with consent recorded in Salesforce and stop on opt-out. Send at most two messages per week.',
    'Salesforce holds lead records and receives policy outcomes from the policy system every day.',
    'Lead routing is automated. Marketing and Compliance approve new messages.',
    'First-contact time is the number of working hours from lead creation to first advisor contact.',
    'A lead is ready once they request a consultation and agree to advisor contact.',
    'Assign by language and product. Sales Operations owns reassignment and follow-up.'
  ];
  const answer=A.contextKit.clarificationRequired(q)?answers[index]:null;
  Object.assign(q,{status:answer?'answered':'skipped',answer,answerLabel:answer,skippedByChoice:!answer,unknown:null});
});`;
