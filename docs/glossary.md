# Glossary

Approved terms for the three project documents. Use the term in the first column. Do not use the words in the last column. The validator reads this table.

| Term | Meaning | Avoid |
|---|---|---|
| application | The software that these documents describe. | app; program; tool |
| user | A person who uses the application. | end user; customer; client |
| administrator | A person who installs, deploys and operates the application. | admin; sysadmin; ops |
| developer | A person who changes the code of the application. | programmer; engineer; dev |
| service | One container definition in a Compose file. | daemon; microservice |
| container | A running copy of an image. | box; sandbox |
| image | A packaged file system that Docker starts as a container. | build artifact |
| repository | The Git storage of the code. | repo |
| deployment | The act of putting a new version on the server. | release; rollout; push live |
| rollback | The return to the previous version after a failed deployment. | revert; undo |
| migration | A versioned file that changes the database schema. | schema script; patch |
| database | The PostgreSQL store of the application data. | datastore; DB |
| secret | A value that gives access, such as a password or a token. | credential; confidential value |
| environment variable | A named setting that is passed to the application process. | env var; config var |
| health check | A test that shows if the application works. | ping; status probe |
| pull request | A request to merge a branch into the main branch. | PR; merge request |
