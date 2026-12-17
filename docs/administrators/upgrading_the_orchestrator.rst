.. _upgrading_the_orchestrator:

Upgrading the orchestrator
--------------------------

Upgrading the orchestrator can be done either in-place or by setting up a new orchestrator next to the old one
and migrating the state from the old to the new instance. The sections below describe the upgrade procedure
for both situations. These procedures can be used for major and non-major version upgrades. Note that
the in-place upgrade procedure cannot be used to migrate from an RPM to a container-based installation.

.. note::

    Make sure to read the new version's changelog for any version specific upgrade notes, before
    proceeding with any of the upgrade procedures mentioned below.

Upgrading the orchestrator in-place
###################################

This section describes how to upgrade an orchestrator in-place.

.. note::
    **Pre-requisite**

    - Before upgrading the orchestrator to a new major version, make sure the old orchestrator is at the latest version available within its major.
    - Upgrades should be done one major version at a time. Upgrading from major
      version :code:`X` to major version :code:`X+2`, should be done by upgrading from :code:`X` to :code:`X+1` and then from :code:`X+1` to :code:`X+2`.
    - Make sure the PostgreSQL version of the database meets the requirements of the new major version of the orchestrator
      and make sure to update it if required. The required version can be found in the compatibility page of the Inmanta documentation
      for the new major version of the orchestrator.


1. Halt all environments (by pressing the ``STOP`` button in the web-console for each environment).
2. Create a backup of the database:

   .. code-block:: bash

       # Write the dump into the filesystem of the container
       podman exec -it inmanta-db pg_dump -U <db_user> -W -h localhost -f /tmp/inmanta.sql <db_name>
       # Copy the dump to the filesystem of the host
       podman cp inmanta-db:/tmp/inmanta.sql .


3. Update the artifact repository to the repository for the new major release:

   Replace the image tag in ``/home/inmanta/.config/containers/systemd/inmanta-server.image`` with
   the one for the new ISO version. This information can be obtained from the container registry.

4. Upgrade the Inmanta server by running the following command(s). It might take some time before the
   orchestrator goes up, as some database migrations will be done.

   .. code-block:: bash

       systemctl --user daemon-reload
       systemctl --user restart inmanta-server-image.service
       systemctl --user restart inmanta-server.service

5. When accessing the web console, all the environments will be visible, and still halted.
6. One environment at a time:

   a. In the **Desired State** page of the environment, click ``Update project & recompile``, accessible via the
   dropdown of the ``Recompile`` button. (``/console/desiredstate?env=<your-env-id>``).

   b. Resume the environment by pressing the green ``Resume`` button in the bottom left corner of the console.

   .. warning::

       Make sure the compilation has finished and was successful.


Upgrading by migrating from one orchestrator to another orchestrator
#######################################################################

This document describes how to upgrade to a new version of the orchestrator by setting
up a new orchestrator next to the existing orchestrator and migrating all the state from
the existing to the new orchestrator. This procedure should be followed when an in-place
upgrade of the orchestrator is not possible e.g. when the operating system needs to be
upgraded alongside the orchestrator.

Terminology
+++++++++++

The procedure below describes how to migrate from one running orchestrator
denoted as the 'old orchestrator' to another one denoted as the 'new orchestrator'.

Procedure
+++++++++


.. note::
    **Pre-requisite**

    - Before upgrading the orchestrator to a new major version, make sure the old orchestrator is at the latest version available within its major.
    - Upgrades should be done one major version at a time. Upgrading from major
      version :code:`X` to major version :code:`X+2`, should be done by upgrading from :code:`X` to :code:`X+1` and then from :code:`X+1` to :code:`X+2`.


1. **[New Orchestrator]**: Make sure the desired version of the orchestrator is installed, by following the
   :ref:`installation instructions<install-server-with-podman>` and set up a project to validate that the orchestrator is configured correctly (config, credentials, access to packages, etc.).
2. **[Old Orchestrator]** Halt all environments (by pressing the ``STOP`` button in the web-console for each environment).
3. **[Old Orchestrator]** Stop and disable the server:

   .. tab-set::

       .. tab-item:: RPM-based installation

           .. code-block:: bash

               sudo systemctl disable --now inmanta-server.service

       .. tab-item:: Container-based installation

           Make sure that the following section is not part of the
           ``/home/inmanta/.config/containers/systemd/inmanta-server.container`` file to prevent it from starting at boot.

           .. code-block:: systemd

               [Install]
               WantedBy=default.target

           Activate the new config and stop the server.

           .. code-block:: bash

               systemctl --user daemon-reload
               systemctl --user stop inmanta-server.service


4. **[Old Orchestrator]** Make a dump of the server database using ``pg_dump``.

   .. tab-set::

       .. tab-item:: RPM-based installation

          .. code-block:: bash

              pg_dump -U <db_user> -W -h <host> -f <db_dump_file> <db_name>

       .. tab-item:: Container-based installation

           .. code-block:: bash

               # Write the dump into the filesystem of the container
               podman exec -it inmanta-db pg_dump -U <db_user> -W -h localhost -f /tmp/inmanta.sql <db_name>
               # Copy the dump to the filesystem of the host
               podman cp inmanta-db:/tmp/inmanta.sql .


5. **[New Orchestrator]** Make sure the server is stopped:

   .. code-block:: bash

       systemctl --user stop inmanta-server.service


6. **[New Orchestrator]** If the database already exists, drop and recreate it. It's not possible to remove a database that is in use. The command below assumes that the ``postgres`` database exists and you want to delete and recreate a database ``<db_name>`` which has a different name than ``postgres``.

   .. code-block:: bash

       # drop the database
       podman exec -it inmanta-db psql -U <db_user> -W -h localhost -c "drop database <db_name>;" postgres

       # re-create it
       podman exec -it inmanta-db bash -c "createdb -U <db_user> -h localhost -W -O <db_user> <db_name>"


7. **[New Orchestrator]** Load the dump of the server database using ``psql``.

   .. code-block:: bash

       podman cp <db_dump_file> inmanta-db:/tmp
       podman exec -it inmanta-db psql -U <db_user> -W -h localhost -f /tmp/<db_dump_file> <db_name>


8. **[New Orchestrator]** Start the orchestrator service, it might take some time before the orchestrator goes up, as some database migration will be done:

   Make sure that the following section is part of the
   ``/home/inmanta/.config/containers/systemd/inmanta-server.container`` file to make the server start at boot.

   .. code-block:: systemd

       [Install]
       WantedBy=default.target

   Activate the new config and start the server.

   .. code-block:: bash

       systemctl --user daemon-reload
       systemctl --user start inmanta-server.service


9. **[New Orchestrator]** When accessing the web console, all the environments will be visible, and still halted.
10. **[New Orchestrator]** One environment at a time:

    a. In the **Desired State** page of the environment, click ``Update project & recompile``, accessible via the
    dropdown of the ``Recompile`` button. (``/console/desiredstate?env=<your-env-id>``).

    b. Resume the environment by pressing the green ``Resume`` button in the bottom left corner of the console.

    .. warning::

        Make sure the compilation has finished and was successful.



.. _upgrading_database_server_os:

Upgrading the operating system of the database server
#####################################################

PostgreSQL sorts text with the sort rules of the database's collation. These rules come from a library of the operating
system of the database server, such as glibc. An upgrade of the operating system, or a newer image of the ``postgres``
container on the same data volume, can change them. An index on a text column that was built with the old rules may then
fail to find some of its rows.

The orchestrator stores text in columns with the ``C`` collation, which compares bytewise and doesn't depend on these
rules. When it starts, it checks whether the rules changed since the database recorded them:

* When no index depends on them, the orchestrator records the new version of the rules and starts. If the database user
  of the orchestrator doesn't own the database, it logs a warning with the command to record the new version instead.
* When an index depends on them, the orchestrator refuses to start, and names these indexes. Rebuild them, then record
  the new version, and start the orchestrator:

  .. code-block:: bash

      podman exec -it inmanta-db psql -U <db_user> -W -h localhost -c "REINDEX INDEX <index>;" <db_name>
      podman exec -it inmanta-db psql -U <db_user> -W -h localhost -c "ALTER DATABASE <db_name> REFRESH COLLATION VERSION;" <db_name>

  Use ``REINDEX DATABASE <db_name>;`` to rebuild all indexes at once.

The commands in this section run ``psql`` in the ``inmanta-db`` container. If PostgreSQL is installed on the host, as in the
:ref:`HA setup<administrators-ha-setup>`, run the same SQL statements on the master node with
``sudo su - postgres -c 'psql <db_name>'``.

Restoring a dump of the database, as in the migration procedure above, builds all the indexes anew, so it doesn't need
these steps.

If rebuilding an index or restoring a dump fails with ``could not create unique index`` and a
``Key (...)=(...) is duplicated`` detail, the old rules let two rows in with the same value. Other data may refer to both
rows, so don't just remove one of them.

.. only:: iso

    For example, ``service_identity_unique`` fails when two service instances have the same service identity. Contact
    Inmanta support with the error message.

.. only:: not iso

    Find the rows with the duplicated value and the data that refers to them. Remove a row only once nothing refers to
    it anymore.

.. note::
    **Upgrading in-place from ISO 9**

    Before ISO 10, the indexes of the orchestrator depend on these rules. The upgrade moves them to the ``C`` collation,
    but the check runs before that. If the rules changed since the database recorded them, the orchestrator refuses to
    start after the upgrade. To avoid this, check the database as the last step before starting the new orchestrator,
    after any upgrade of PostgreSQL or of its container image:

    .. code-block:: bash

        podman exec -it inmanta-db psql -U <db_user> -W -h localhost -c "SELECT datcollversion <> pg_database_collation_actual_version(oid) AS changed FROM pg_database WHERE datname = current_database();" <db_name>

    If it returns ``t``, rebuild all indexes and record the new version. Rebuilding all indexes can take several minutes
    on a large database.

    .. code-block:: bash

        podman exec -it inmanta-db psql -U <db_user> -W -h localhost -c "REINDEX DATABASE <db_name>;" <db_name>
        podman exec -it inmanta-db psql -U <db_user> -W -h localhost -c "ALTER DATABASE <db_name> REFRESH COLLATION VERSION;" <db_name>
