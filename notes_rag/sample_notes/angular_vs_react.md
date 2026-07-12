# Angular vs React — practical notes from shipping both

Angular gives you more out of the box: routing, forms, HTTP client, DI, and a
strong opinionated structure. That's genuinely valuable on a large enterprise
codebase with many contributors over years, because it reduces bikeshedding
about "how do we structure this."

React gives you more flexibility but that flexibility has a cost: every team
ends up building or choosing their own routing, state management, and forms
approach, and those choices diverge across projects.

For our wealth management platform (long-lived, many engineers, strict
compliance requirements), Angular's opinionated structure has been a net
positive. For a fast-moving internal tool built by 2 people, React would
probably have been faster to ship.

TypeScript is not optional in either case for anything beyond a small
project — the type safety pays for itself on any codebase more than a few
weeks old.
