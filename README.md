# Wishlists

[![CI Build](https://github.com/CSCI-GA-2820-FA26-003/wishlists/actions/workflows/ci.yml/badge.svg)](https://github.com/CSCI-GA-2820-FA26-003/wishlists/actions/workflows/ci.yml)
[![codecov](https://codecov.io/gh/CSCI-GA-2820-FA26-003/wishlists/branch/master/graph/badge.svg)](https://codecov.io/gh/CSCI-GA-2820-FA26-003/wishlists)

Wishlist service for NYU CSCI-GA.2820-003, DevOps and Agile Methodologies. Customers can create named wishlists to keep track of products they want to buy.

Built with Flask, SQLAlchemy, and PostgreSQL.

The team deployment runs on OpenShift at https://wishlists-sq2335-dev.apps.rm3.7wse.p1.openshiftapps.com, with the API documentation at https://wishlists-sq2335-dev.apps.rm3.7wse.p1.openshiftapps.com/apidocs/.

## Local Setup

You will need Git, Docker Desktop, and VS Code with the Dev Containers extension.

1. Start Docker Desktop.
2. Clone the repository:

```bash
   git clone https://github.com/CSCI-GA-2820-FA26-003/wishlists.git
   cd wishlists
```

3. Open the `wishlists` folder in VS Code.
4. Open the Command Palette and select **Dev Containers: Reopen in Container**.
5. Wait for the container setup to finish, then open a terminal in VS Code.

The setup installs the Python dependencies and starts PostgreSQL in a separate container. Run the commands below in the development container's terminal, from `/app`.

## Running the Service

```bash
honcho start
```

Open <http://localhost:8080/>. The root URL opens the administration web page, which calls the REST API described below. The API itself starts at `/api/wishlists`. If VS Code forwards a different local port, use the address in the Ports tab. Stop the server with `Ctrl+C`.

## Running in Kubernetes

The service and its PostgreSQL database can also run on a local K3D cluster inside the development container. Stop `honcho` first, because the cluster's load balancer also uses port 8080.

```bash
make cluster   # create the nyu-devops cluster with a registry at cluster-registry:5000
make build     # build the cluster-registry:5000/wishlists:1.0 image from the Dockerfile
make push      # push the image to the cluster registry
make deploy    # apply everything in k8s/
```

Wait until both pods are `Running`:

```bash
kubectl get pods
```

The service is then reachable through the ingress at <http://localhost:8080/>:

```bash
curl -i http://localhost:8080/health
curl -i http://localhost:8080/api/wishlists
```

`k8s/postgres/` runs PostgreSQL as a StatefulSet with a persistent volume, and its `postgres-creds` Secret holds the `DATABASE_URI` the service reads. The service waits for the database before it starts, and Kubernetes checks it through `/health`. Remove the cluster with `make cluster-rm`.

If `make push` cannot find `cluster-registry`, the development container has lost its hosts entry after a restart. Add it again with:

```bash
sudo bash -c "echo '127.0.0.1    cluster-registry' >> /etc/hosts"
```

## Deploying to OpenShift

Each teammate deploys to their own OpenShift project. Log in first: in the web console, open the menu under your user name, choose **Copy login command**, and run the `oc login` command it shows. Check that you are in your project:

```bash
oc whoami
oc project -q    # should print <your-username>-dev
```

PostgreSQL is deployed by hand, not by the pipeline, using the same manifests as the local cluster:

```bash
oc apply -f k8s/postgres
oc get pods      # wait until postgres-0 is 1/1 Running
oc exec postgres-0 -- psql -U postgres -c '\l'    # lists the wishlists database
```

The pipeline's deploy task expects PostgreSQL to be running already, because the service waits for the database before it starts.

## CD Pipeline

The `.tekton/` folder holds the Tekton pipeline that delivers every change on `master` to OpenShift. `cd-pipeline` runs these tasks in the shared workspace:

| Task | Runs after | What it does |
| --- | --- | --- |
| `git-clone` | | Clones this repository |
| `pylint` | `git-clone` | Lints `service/` |
| `pytest-env` | `git-clone` | Runs the unit tests against the Postgres in the project |
| `buildah` | `pylint`, `pytest-env` | Builds the image from `Dockerfile` and pushes it as `IMAGE_NAME` |
| `deploy-image` | `buildah` | Sets the `k8s/deployment.yaml` image to `IMAGE_NAME`, applies the Deployment and Service, and waits up to 5 minutes for the rollout |
| `behave` | `deploy-image` | Runs the BDD scenarios against the deployed admin page |

If the new pods do not become ready in time, `deploy-image` fails and so does the run. A failed BDD scenario also fails the run.

| File | Creates |
| --- | --- |
| `.tekton/workspace.yaml` | `pipeline-pvc`, the PersistentVolumeClaim that holds the shared workspace |
| `.tekton/tasks.yaml` | The custom tasks from `lab-openshift`: `pylint`, `pytest-env`, `deploy-image`, `apply-manifests` and `behave` |
| `.tekton/pipeline.yaml` | `cd-pipeline` and its parameters |

| Parameter | Default | Meaning |
| --- | --- | --- |
| `GIT_REPO` | `https://github.com/CSCI-GA-2820-FA26-003/wishlists.git` | Repository to clone |
| `GIT_REF` | `master` | Branch, tag or commit to clone |
| `APP_NAME` | `wishlists` | Name of the application |
| `IMAGE_NAME` | `image-registry.openshift-image-registry.svc:5000/$(context.pipelineRun.namespace)/wishlists:latest` | Image to build and deploy |
| `BASE_URL` | `https://wishlists-sq2335-dev.apps.rm3.7wse.p1.openshiftapps.com` | Route URL for the BDD scenarios |

Log in to OpenShift first: in the web console, open the menu under your user name, choose **Copy login command**, and run the `oc login` command it shows. If it answers `Using project ""`, select your project with `oc project <your-username>-dev`.

The pipeline needs Postgres and its `postgres-creds` Secret, so deploy them first if `oc get pods` does not list `postgres-0` (see [Deploying to OpenShift](#deploying-to-openshift)). Create the Route once to reach the service from outside the cluster. `--port` is needed because the `wishlists` Service only exists after the first run, and `--insecure-policy=Redirect` sends `http://` requests to `https://`:

```bash
oc apply -f k8s/postgres
oc create route edge wishlists --service=wishlists --port=8080 --insecure-policy=Redirect
```

Then create the pipeline resources in the project:

```bash
oc apply -f .tekton/workspace.yaml
oc apply -f .tekton/tasks.yaml
oc apply -f .tekton/pipeline.yaml
```

Start a run with the `pipeline-pvc` workspace and follow its log:

```bash
tkn pipeline start cd-pipeline \
  --workspace name=pipeline-workspace,claimName=pipeline-pvc \
  --param IMAGE_NAME=image-registry.openshift-image-registry.svc:5000/$(oc project -q)/wishlists:$(git rev-parse --short origin/master) \
  --param BASE_URL="https://$(oc get route wishlists -o jsonpath='{.spec.host}')" \
  --use-param-defaults \
  --showlog
```

Pass `IMAGE_NAME` with a new tag on every manual run, such as the short commit SHA above. A Deployment only rolls out when its image reference changes, so a second run with the default `latest` tag would build a new image and deploy nothing. `tkn pipelinerun list` shows past runs, and `tkn pipelinerun logs --last` shows the log of the latest one.

After a run, check the deployed image and the service:

```bash
oc get deployment wishlists -o jsonpath='{.spec.template.spec.containers[0].image}'; echo
curl -s https://$(oc get route wishlists -o jsonpath='{.spec.host}')/health
```

The image should be the `IMAGE_NAME` of the run, and the health check should return `{"status":"OK"}`.

## Deploying from GitHub

Every push to `master`, such as a merged pull request, starts `cd-pipeline` on the team's OpenShift project, so each change is tested and deployed without anyone starting a run by hand.

| File | Creates |
| --- | --- |
| `.tekton/events/event_listener.yaml` | `cd-listener`, the EventListener that receives the GitHub webhook |
| `.tekton/events/trigger.yaml` | `cd-trigger`, which passes on only pushes to `master` |
| `.tekton/events/trigger_binding.yaml` | `cd-binding`, which reads the repository URL, its name and the pushed commit from the webhook |
| `.tekton/events/trigger_template.yaml` | `cd-template`, which starts a PipelineRun of `cd-pipeline` that clones the pushed commit and tags the image with its SHA |

The cluster owner sets this up once, after the pipeline and the `wishlists` Route:

```bash
oc apply -f .tekton/events/
oc create route edge cd-pipeline --service=el-cd-listener --port=8080
echo "https://$(oc get route cd-pipeline -o jsonpath='{.spec.host}')"
```

The printed URL is the Payload URL of the repository's webhook (**Settings**, **Webhooks**), with content type `application/json` and only the push event. Adding a webhook needs Admin rights on the repository.

The runs share the `pipeline-pvc` workspace, so merge one pull request at a time and let its run finish before merging the next. `tkn pipelinerun list` shows the runs the webhook started.

## Tests and Code Checks

Run all tests:

```bash
make test
```

Tests must pass with at least 95% coverage. They clear Wishlist and Item records in the configured database, so only run them against a development or test database.

Run the code checks:

```bash
make lint
```

This runs Flake8 and Pylint. Check the output for errors and warnings, even if the command finishes.

## BDD Tests

The `features/` folder holds Behavior Driven Development tests written in Gherkin and run with behave. They drive the web interface with Selenium in a headless Chrome browser, so the service must be running first. The `Background` of the feature loads known test data through the REST API, the same approach as the course's lab-flask-bdd.

In one terminal start the service:

```bash
honcho start
```

In a second terminal run the scenarios:

```bash
make bdd
```

behave reads `BASE_URL` (default `http://localhost:8080`) to find the service, so the same scenarios can run against a deployed instance by pointing it at that address.

## Adding items from the admin page

Enter a Wishlist ID and click **Retrieve** to see its first item. To add another
item, enter a product ID and an optional note, then click **Add Item**. The
page shows the new item ID and its purchased status. Click **Purchase** to
mark the displayed item as purchased. **Clear** resets both
the wishlist and item fields.

## Searching from the admin page

Click **Search** with an empty form to list every wishlist in the table.
Enter a Customer ID first to list only that customer's wishlists, or only a
Name to match that name exactly. A search with no match shows an empty table.

## API

Open [Swagger UI at /apidocs/](http://localhost:8080/apidocs/) to explore the API and try its operations.

Every response with a body is JSON; successful `DELETE` requests return `204 No Content` with an empty body. `POST` and `PUT` requests must send `Content-Type: application/json`.

| Method | Path | Purpose | Success |
| --- | --- | --- | --- |
| GET | `/` | Administration web page (HTML) | `200 OK` |
| GET | `/health` | Application health: `{"status": "OK"}` | `200 OK` |
| GET | `/api/wishlists` | List wishlists, optionally filtered by `customer_id` or `name` | `200 OK` |
| POST | `/api/wishlists` | Create a wishlist | `201 Created` + `Location` header |
| GET | `/api/wishlists/{id}` | Read one wishlist with its items | `200 OK` |
| PUT | `/api/wishlists/{id}` | Update a wishlist's name and customer | `200 OK` |
| DELETE | `/api/wishlists/{id}` | Delete a wishlist and its items | `204 No Content` |
| POST | `/api/wishlists/{id}/items` | Add an item | `201 Created` + `Location` header |
| GET | `/api/wishlists/{id}/items/{item_id}` | Read an item | `200 OK` |
| GET | `/api/wishlists/{id}/items` | List items in a wishlist | `200 OK` |
| PUT | `/api/wishlists/{id}/items/{item_id}` | Update an item | `200 OK` |
| PUT | `/api/wishlists/{id}/items/{item_id}/purchase` | Mark an item as purchased | `200 OK` |
| DELETE | `/api/wishlists/{id}/items/{item_id}` | Delete an item | `204 No Content` |

### Wishlist JSON

```json
{
  "customer_id": 123,
  "id": 7,
  "items": [
    {"id": 1, "note": "red one", "product_id": 456, "purchased": false, "wishlist_id": 7}
  ],
  "name": "Birthday"
}
```

| Field | Type | Notes |
| --- | --- | --- |
| `id` | Integer | Generated by the database. Never read from a request body. |
| `name` | String | Required. At most 63 characters. Cannot be empty or contain only whitespace. |
| `customer_id` | Integer | Required. Identifies the customer and must fit in a 32-bit integer. A customer can have several wishlists, including ones with the same name. |
| `items` | Array | Items in the wishlist. Each item has an `id`, `wishlist_id`, `product_id`, an optional `note` and a `purchased` flag. Add items through the item endpoint after creating the wishlist. |

### GET /

Returns the administration web page as HTML, not JSON. Every other endpoint returns JSON.

### GET /api/wishlists

Returns a JSON array of wishlists ordered by id, each in the format above. Returns `[]` when there are none.

Optional query parameters:

- `customer_id` (integer): only wishlists owned by that customer.
- `name` (exact match): only wishlists with that name.

If both are given, `customer_id` is used and `name` is ignored. A query with no match returns `200 OK` with `[]`.

```bash
curl -i http://localhost:8080/api/wishlists
curl -i "http://localhost:8080/api/wishlists?customer_id=1"
curl -i "http://localhost:8080/api/wishlists?name=Birthday"
```

- `400 Bad Request`: `customer_id` is not an integer.

### POST /api/wishlists

Creates an empty wishlist. The body needs `name` and `customer_id`. `items` may be omitted or sent as `[]`.

```bash
curl -i -X POST http://localhost:8080/api/wishlists \
  -H 'Content-Type: application/json' \
  -d '{"name": "Birthday", "customer_id": 123}'
```

Returns `201 Created` with the new wishlist in the body and a `Location` header pointing to it, for example `http://localhost:8080/api/wishlists/7`.

- `400 Bad Request`: missing or invalid `name` or `customer_id` (including a `name` longer than 63 characters), or a non-empty `items` list.
- `415 Unsupported Media Type`: the request is not JSON.

### GET /api/wishlists/{id}

```bash
curl -i http://localhost:8080/api/wishlists/7
```

Returns `200 OK` with the wishlist and its items, ordered by item id.

- `404 Not Found`: no wishlist with that id.

### PUT /api/wishlists/{id}

Updates `name` and `customer_id`. An `id` or `items` in the body is ignored; items are managed through their own endpoints.

```bash
curl -i -X PUT http://localhost:8080/api/wishlists/7 \
  -H 'Content-Type: application/json' \
  -d '{"name": "2026 Birthday Wishlist", "customer_id": 123}'
```

Returns `200 OK` with the updated wishlist.

- `400 Bad Request`: missing or invalid `name` or `customer_id` (including a `name` longer than 63 characters), or a body that is not a JSON object.
- `404 Not Found`: no wishlist with that id.
- `415 Unsupported Media Type`: the request is not JSON.

### DELETE /api/wishlists/{id}

```bash
curl -i -X DELETE http://localhost:8080/api/wishlists/7
```

Returns `204 No Content` with an empty body and deletes the wishlist's items with it. Deleting an id that does not exist also returns `204`, so the call is idempotent.

### Items

An item belongs to one wishlist. `product_id` must be a 32-bit integer; `note` is an optional string of at most 255 characters, or null. The service stores the product ID but does not check a separate product catalog. `purchased` is a boolean that starts as `false`. Body fields `id`, `wishlist_id` and `purchased` are ignored on create and update; `purchased` only changes through the purchase action.

Use the wishlist ID returned by `POST /api/wishlists`, then add an item:

```bash
WISHLIST_ID=7  # Replace with the ID returned by your request
curl -i -X POST http://localhost:8080/api/wishlists/$WISHLIST_ID/items \
  -H 'Content-Type: application/json' \
  -d '{"product_id": 456, "note": "red one"}'
```

This returns `201` with the saved item and its URL in `Location`. Use the returned item ID for the following requests:

```bash
ITEM_ID=1  # Replace with the new item ID
curl -i http://localhost:8080/api/wishlists/$WISHLIST_ID/items/$ITEM_ID
curl -i http://localhost:8080/api/wishlists/$WISHLIST_ID/items

curl -i -X PUT http://localhost:8080/api/wishlists/$WISHLIST_ID/items/$ITEM_ID \
  -H 'Content-Type: application/json' \
  -d '{"product_id": 456, "note": "blue one instead"}'

curl -i -X DELETE http://localhost:8080/api/wishlists/$WISHLIST_ID/items/$ITEM_ID
```

Read and update return the item JSON. List returns an array ordered by item id, or `[]` for an empty wishlist. `PUT` requires `product_id`; omitting `note` clears it. Deleting an item leaves its wishlist and the other items unchanged.

- `400`: invalid JSON or missing/invalid item fields on create or update, including a `note` longer than 255 characters.
- `415`: create or update request without `Content-Type: application/json`.
- `404`: parent wishlist does not exist, the item belongs to another wishlist, or a read/update requests a missing item.

Deleting a missing or already deleted item returns `204` with no body, as long as the parent wishlist exists. Deleting an item that belongs to another wishlist still returns `404` and leaves it unchanged.

### Purchase an item

To mark an existing item as purchased:

```bash
curl -i -X PUT http://localhost:8080/api/wishlists/$WISHLIST_ID/items/$ITEM_ID/purchase
```

No body or `Content-Type` header is needed. The response is `200 OK` with the
item JSON and `purchased: true`. A later GET returns the saved value. Repeating
the request returns `200` and leaves it purchased; other fields stay unchanged.
A missing wishlist, missing item, or item belonging to another wishlist returns
JSON `404` without changing the item.

### Errors

Every error is returned as JSON in this format, never as HTML:

```json
{"error": "Not Found", "message": "404 Not Found: Wishlist with id '7' was not found.", "status": 404}
```

`error` is the standard name of the status code, such as `Bad Request`, `Not Found`, `Method Not Allowed` or `Unsupported Media Type`, and `message` says what went wrong. The format is the same for the API under `/api` and for every other URL, such as `/health` or an unknown path.

`405 Method Not Allowed` responses include an `Allow` header listing the supported methods. `500 Internal Server Error` responses return a generic message; details are only written to the log.

Bad data is always a client error, never a `500`: a missing body, an empty body, malformed JSON, a JSON list, string or number instead of an object, a missing field or a field of the wrong type return `400`, a `Content-Type` other than `application/json` returns `415`, and a `customer_id` filter that is not an integer returns `400`.

A number too large for the database's 32-bit integer columns is not a server error. Such an id in the URL is treated as a record that does not exist, such a `customer_id` filter matches nothing, and such a `customer_id` or `product_id` in a body returns `400`. When the database itself refuses a record, the `400` message is only `The record could not be saved` or `The record could not be deleted`, and the database's own error goes to the service log.

## Project Layout

| Path | Contents |
| --- | --- |
| `service/models/` | Wishlist and Item models |
| `service/routes.py` | API routes |
| `service/common/` | Error handlers, logging, status codes and CLI commands |
| `tests/` | Model and API tests, test data factories |
| `features/` | BDD scenarios in Gherkin and the Selenium step definitions |
| `.devcontainer/` | Development container and PostgreSQL configuration |
| `Dockerfile` | Production image for the service |
| `k8s/` | Kubernetes manifests for the service, with PostgreSQL in `k8s/postgres/` |
| `.tekton/` | Tekton CD pipeline for OpenShift, its custom tasks, the workspace claim, and the GitHub trigger in `.tekton/events/` |
| `Makefile` | Development commands |

## License

Copyright (c) 2016, 2025 [John Rofrano](https://www.linkedin.com/in/JohnRofrano/). All rights reserved.

Licensed under the Apache License. See [LICENSE](LICENSE)

This repository is part of the New York University (NYU) masters class: **CSCI-GA.2820-003 DevOps and Agile Methodologies** created and taught by [John Rofrano](https://cs.nyu.edu/~rofrano/), Adjunct Instructor, NYU Courant Institute, Graduate Division, Computer Science, and NYU Stern School of Business.
