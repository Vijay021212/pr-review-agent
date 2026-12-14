# Lending

Books and members are kept in memory for now, each under its key: a book under its ISBN,
a member under the number on their card.

- `add_book()` and `add_member()` check every field first and refuse a key that exists.
- Tags group records for the librarians: "new", "local author", "school".
- `weekly_line()` gives the line of the weekly report about the loans that came back.

The report counts only returned loans; loans still out are in the overdue report.
