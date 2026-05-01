We have to create a generator similar to what is provided on folder @example-02 that will build the typescript classes.
The idea is to have an ORM like experience, kind of like prisma provides (@example-01 folder) when consuming data from Cognite.
This project deals only with the generator and not the engine that will actually transform what the classes/intefraces the generator provides into the actual cognite queries.
At the end the idea is to have a CLI that can generate both python and typescript classes to work with the engine (built in another project). We have somewhat of a contract on @example-01/main.ts that the engine expects.
We need an excelent developer experience here. We are going to limit the queries to basic level, not deep nesting, not filter by edges (but filtering resulting edges), we want the possibility for the users to indicate what properties should be returned, if a nested set should be included or not, etc.

DX is priority
I don't think we want classes if possible since they bloat the output bundled JS.

