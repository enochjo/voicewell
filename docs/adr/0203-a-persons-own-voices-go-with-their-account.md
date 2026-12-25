# 203. A person's own voices go with their Account

An Enrolled voice belongs to its Group, and nothing says whose it is until a Member says "This is my voice". Deleting that person's Account then deletes the voice from every Group, shared ones too. Any Member may delete any of their Group's voices.

Whose a voice is has a table of its own. A session saves the whole voice each time it hears more of it, so a tie kept inside the voice would be overwritten at the next save. When a session makes two Enrolled voices into one, the one that goes takes its tie with it, so the person has to say so again.

The id of a deleted voice is kept, and nothing else of it. A session whose first save was kept, but whose answer was lost, asks again as if the voice were new, and only that id tells the Front desk not to save it again.

Payments, Receipts and the records of sessions stay after an Account is deleted, under its old number, without the person's name or email. They show what each Host paid and why, and the session records are the evidence for the Receipts, so they stay as long as those do. They keep the Group's name, which people make up and may hold a name, so the words beside Delete Account say so.
