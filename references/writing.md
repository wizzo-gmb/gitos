# Writing instructions

Use these rules for text that a person or an agent acts on. That means briefs, orders, steps, reports and printed
messages. The rules make a sentence harder to read two ways. They do not apply to code, to command lines or to
quoted words.

"Checked" means that `wording.py` reports it. "Read" means that the writer and the reviewer look for it.

1. **Keep a step to 20 words, and any other sentence to 25.** (Checked.)
   Write "Run the migration on a copy. Compare the row counts."
2. **Do not use a semicolon.** Write two sentences, or a list. (Checked.)
   Write "The build failed. The cache is stale."
3. **Use the listed verbs in a step, each with its one meaning.** (Checked.)
   Write "Check the response code", not "Validate the response code".
4. **Do not leave the limit to the reader.** Name the number, the case or the person. (Checked.)
   Write "Retry three times", not "Retry as needed".
5. **Give one instruction in each sentence.** Two actions stay together only when they happen at the same time.
   (Checked, as a note.)
   Write "Stop the server. Then delete the lock file."
6. **Put the condition before the instruction.** (Read.)
   Write "If the test fails, save the log."
7. **Start a step with its verb, and name who acts.** (Read.)
   Write "The deploy script tags the commit", not "The commit is tagged".
8. **Use one name for one thing.** Do not change the word to vary the style. (Checked for listed words.)
   A sentence starts with "It" or "This" only when the sentence before names one thing that it can mean.
   Otherwise repeat the name. (Read.)
   If the text calls it a "job", do not call it a "task" in the next line.
9. **Set three or more parallel items as a list.** (Read.)
   A list of files to edit goes one file to a line.

## Verbs for steps

| Verb | It means | Do not write |
|---|---|---|
| read | take in a file or a page | obtain, consult |
| check | compare a thing with what you expect | validate, ensure, inspect, examine |
| verify | check landed work against its order | |
| ask | get an answer from a person | confirm |
| decide | choose between options | determine |
| run | execute a command or a script | execute, invoke |
| start | begin a process | launch, spawn |
| stop | end a process | terminate, kill |
| write | put text into a file | |
| edit | change what a file says | modify |
| add | put a new item in | |
| remove | take an item out of a list or a file | |
| delete | destroy a file or a branch | erase |
| record | write a fact into the ledger or the brain | |
| report | give your caller the result | |
| tell | say something to the operator | |
| show | put something on a screen | display |
| use | work with a tool or a file | utilize, leverage |
| do | carry out a task | perform |
| close | end a card or a loose end | |
| resolve | finish a work-order and move it | |
| dispatch | start a worker on a work-order | |
| commit | save a change in git | |
| merge | join one branch into another | |
| land | get finished work into the main branch | |

Other verbs are allowed. The list fixes the meaning of the common ones and names the words that they replace.
