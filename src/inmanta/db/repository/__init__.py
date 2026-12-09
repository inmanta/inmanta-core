"""
Copyright 2026 Inmanta
Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at
    http://www.apache.org/licenses/LICENSE-2.0
Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
Contact: code@inmanta.com
"""

# The repositories: the statements that read and write the tables described by inmanta.db.models.
#
# One module per topic. This file stays empty, so that importing one repository does not load the others.
#
# A repository runs its statements on the session or the asyncpg connection it gets from the caller, so that they are
# part of the transaction of the caller. The caller owns that transaction: a repository never commits a session.
