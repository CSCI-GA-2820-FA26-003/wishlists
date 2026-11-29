######################################################################
# Copyright 2016, 2024 John J. Rofrano. All Rights Reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
######################################################################

"""
Wishlist Service

This service implements a REST API that allows you to Create, Read, Update,
Delete and List wishlists and the items in them, and to mark an item as
purchased. The API is built with Flask-RESTX and lives under /api.

Paths:
------
GET / - Displays the administration web page
GET /health - Reports that the service is running
GET /api/wishlists - Returns a list of all the Wishlists
POST /api/wishlists - Creates a new Wishlist
GET /api/wishlists/{wishlist_id} - Returns the Wishlist with that id
PUT /api/wishlists/{wishlist_id} - Updates the Wishlist with that id
DELETE /api/wishlists/{wishlist_id} - Deletes the Wishlist with that id
GET /api/wishlists/{wishlist_id}/items - Returns the Items of a Wishlist
POST /api/wishlists/{wishlist_id}/items - Adds an Item to a Wishlist
GET /api/wishlists/{wishlist_id}/items/{item_id} - Returns the Item with that id
PUT /api/wishlists/{wishlist_id}/items/{item_id} - Updates the Item with that id
DELETE /api/wishlists/{wishlist_id}/items/{item_id} - Deletes the Item with that id
PUT /api/wishlists/{wishlist_id}/items/{item_id}/purchase - Marks the Item as purchased
"""

from flask import jsonify, request, abort
from flask import current_app as app  # Import Flask application
from flask_restx import Api, Resource
from service.models import Wishlist, Item
from service.common import status  # HTTP Status Codes

######################################################################
# Configure Swagger before initializing it
######################################################################
api = Api(
    app,
    version=app.config["VERSION"],
    title="Wishlist REST API Service",
    description="Wishlists for the customers of an eCommerce site, and the items in them.",
    default="wishlists",
    default_label="Wishlist operations",
    doc="/apidocs/",
    prefix="/api",
)


######################################################################
# GET INDEX
######################################################################
@app.route("/")
def index():
    """Serve the administration web page"""
    app.logger.info("Request for the admin page")
    return app.send_static_file("index.html")


######################################################################
# GET HEALTH
######################################################################
@app.route("/health", methods=["GET"])
def health():
    """Report that the Flask application is responding."""
    app.logger.info("Request for health check")
    return jsonify(status="OK"), status.HTTP_200_OK


######################################################################
#  U T I L I T Y   F U N C T I O N S
######################################################################
def check_content_type(content_type):
    """Checks that the media type is correct"""
    if "Content-Type" not in request.headers:
        app.logger.error("No Content-Type specified.")
        abort(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            f"Content-Type must be {content_type}",
        )

    if request.mimetype == content_type:
        return

    app.logger.error("Invalid Content-Type: %s", request.headers["Content-Type"])
    abort(
        status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        f"Content-Type must be {content_type}",
    )


######################################################################
#  PATH: /wishlists/{wishlist_id}
######################################################################
@api.route("/wishlists/<int:wishlist_id>")
class WishlistResource(Resource):
    """
    WishlistResource class

    Allows the manipulation of a single Wishlist
    GET /wishlists/{wishlist_id} - Returns the Wishlist with that id
    PUT /wishlists/{wishlist_id} - Updates the Wishlist with that id
    DELETE /wishlists/{wishlist_id} - Deletes the Wishlist with that id
    """

    # ------------------------------------------------------------------
    # READ A WISHLIST
    # ------------------------------------------------------------------
    def get(self, wishlist_id):
        """
        Retrieve a single Wishlist

        This endpoint will return a Wishlist, with its Items, based on its id
        """
        app.logger.info("Request to Retrieve a Wishlist with id [%s]", wishlist_id)

        wishlist = Wishlist.find(wishlist_id)
        if not wishlist:
            abort(
                status.HTTP_404_NOT_FOUND,
                f"Wishlist with id '{wishlist_id}' was not found.",
            )

        app.logger.info("Returning Wishlist: %s", wishlist.name)
        return wishlist.serialize(), status.HTTP_200_OK

    # ------------------------------------------------------------------
    # UPDATE AN EXISTING WISHLIST
    # ------------------------------------------------------------------
    def put(self, wishlist_id):
        """
        Update a Wishlist

        This endpoint will update the name and customer_id of a Wishlist.
        Items are managed through their own endpoints, so any items in the
        body are ignored.
        """
        app.logger.info("Request to Update a Wishlist with id [%s]", wishlist_id)
        if not request.is_json:
            abort(
                status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                "Content-Type must be application/json",
            )

        wishlist = Wishlist.find(wishlist_id)
        if not wishlist:
            abort(
                status.HTTP_404_NOT_FOUND,
                f"Wishlist with id '{wishlist_id}' was not found.",
            )

        data = api.payload
        if isinstance(data, dict):
            # deserialize() appends items, which would duplicate the existing ones
            data.pop("items", None)
        wishlist.deserialize(data)
        wishlist.update()

        app.logger.info("Wishlist with id [%s] updated.", wishlist.id)
        return wishlist.serialize(), status.HTTP_200_OK

    # ------------------------------------------------------------------
    # DELETE A WISHLIST
    # ------------------------------------------------------------------
    def delete(self, wishlist_id):
        """
        Delete a Wishlist

        This endpoint will delete a Wishlist and its Items, if it exists
        """
        app.logger.info("Request to delete wishlist with id: %s", wishlist_id)
        wishlist = Wishlist.find(wishlist_id)
        if wishlist is not None:
            wishlist.delete()
        return "", status.HTTP_204_NO_CONTENT


######################################################################
#  PATH: /wishlists
######################################################################
@api.route("/wishlists")
class WishlistCollection(Resource):
    """Handles all interactions with collections of Wishlists"""

    # ------------------------------------------------------------------
    # LIST ALL WISHLISTS
    # ------------------------------------------------------------------
    def get(self):
        """
        List Wishlists

        This endpoint will return all Wishlists, optionally filtered by customer_id or name
        """
        app.logger.info("Request to list wishlists")
        customer_id = request.args.get("customer_id")
        name = request.args.get("name")

        if customer_id is not None:
            try:
                customer_id = int(customer_id)
            except ValueError:
                abort(status.HTTP_400_BAD_REQUEST, f"customer_id must be an integer, got '{customer_id}'")
            app.logger.info("Filtering by customer_id: %s", customer_id)
            wishlists = Wishlist.find_by_customer(customer_id)
        elif name is not None:
            app.logger.info("Filtering by name: %s", name)
            wishlists = Wishlist.find_by_name(name)
        else:
            wishlists = Wishlist.all()

        return [wishlist.serialize() for wishlist in wishlists], status.HTTP_200_OK

    # ------------------------------------------------------------------
    # ADD A NEW WISHLIST
    # ------------------------------------------------------------------
    def post(self):
        """
        Create a Wishlist

        This endpoint will create an empty Wishlist from the name and customer_id in the body
        """
        app.logger.info("Request to create a wishlist")
        if not request.is_json:
            abort(
                status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                "Content-Type must be application/json",
            )

        data = api.payload
        # Items are added separately after the wishlist is created.
        if isinstance(data, dict) and data.get("items"):
            abort(status.HTTP_400_BAD_REQUEST, "Add items after creating the wishlist")

        wishlist = Wishlist()
        wishlist.deserialize(data)
        wishlist.create()

        location = api.url_for(WishlistResource, wishlist_id=wishlist.id, _external=True)
        app.logger.info("Created wishlist with ID %s", wishlist.id)
        return wishlist.serialize(), status.HTTP_201_CREATED, {"Location": location}


######################################################################
#  PATH: /wishlists/{wishlist_id}/items/{item_id}
######################################################################
@api.route("/wishlists/<int:wishlist_id>/items/<int:item_id>")
class ItemResource(Resource):
    """
    ItemResource class

    Allows the manipulation of a single Item of a Wishlist
    GET /wishlists/{wishlist_id}/items/{item_id} - Returns the Item with that id
    PUT /wishlists/{wishlist_id}/items/{item_id} - Updates the Item with that id
    DELETE /wishlists/{wishlist_id}/items/{item_id} - Deletes the Item with that id
    """

    # ------------------------------------------------------------------
    # READ AN ITEM
    # ------------------------------------------------------------------
    def get(self, wishlist_id, item_id):
        """
        Retrieve a single Item

        This endpoint will return an Item, only from its own Wishlist
        """
        app.logger.info("Request to read item %s in wishlist %s", item_id, wishlist_id)
        if Wishlist.find(wishlist_id) is None:
            abort(status.HTTP_404_NOT_FOUND, f"Wishlist with id '{wishlist_id}' was not found.")
        item = Item.find(item_id)
        if item is None or item.wishlist_id != wishlist_id:
            abort(status.HTTP_404_NOT_FOUND, f"Item with id '{item_id}' was not found in this wishlist.")
        return item.serialize(), status.HTTP_200_OK

    # ------------------------------------------------------------------
    # UPDATE AN ITEM
    # ------------------------------------------------------------------
    def put(self, wishlist_id, item_id):
        """
        Update an Item

        This endpoint will replace the product_id and the optional note of an Item
        """
        app.logger.info("Request to update item %s in wishlist %s", item_id, wishlist_id)
        check_content_type("application/json")
        if Wishlist.find(wishlist_id) is None:
            abort(status.HTTP_404_NOT_FOUND, f"Wishlist with id '{wishlist_id}' was not found.")
        item = Item.find(item_id)
        if item is None or item.wishlist_id != wishlist_id:
            abort(status.HTTP_404_NOT_FOUND, f"Item with id '{item_id}' was not found in this wishlist.")
        item.deserialize(api.payload)
        item.update()
        return item.serialize(), status.HTTP_200_OK

    # ------------------------------------------------------------------
    # DELETE AN ITEM
    # ------------------------------------------------------------------
    def delete(self, wishlist_id, item_id):
        """
        Delete an Item

        This endpoint will delete an Item without removing its Wishlist
        """
        app.logger.info("Request to delete item %s in wishlist %s", item_id, wishlist_id)
        if Wishlist.find(wishlist_id) is None:
            abort(status.HTTP_404_NOT_FOUND, f"Wishlist with id '{wishlist_id}' was not found.")
        item = Item.find(item_id)
        if item is None:
            return "", status.HTTP_204_NO_CONTENT
        if item.wishlist_id != wishlist_id:
            abort(status.HTTP_404_NOT_FOUND, f"Item with id '{item_id}' was not found in this wishlist.")
        item.delete()
        return "", status.HTTP_204_NO_CONTENT


######################################################################
#  PATH: /wishlists/{wishlist_id}/items
######################################################################
@api.route("/wishlists/<int:wishlist_id>/items")
class ItemCollection(Resource):
    """Handles all interactions with the collection of Items of a Wishlist"""

    # ------------------------------------------------------------------
    # LIST ITEMS IN A WISHLIST
    # ------------------------------------------------------------------
    def get(self, wishlist_id):
        """
        List the Items of a Wishlist

        This endpoint will return the Items that belong to one Wishlist
        """
        app.logger.info("Request to list items in wishlist %s", wishlist_id)
        wishlist = Wishlist.find(wishlist_id)
        if wishlist is None:
            abort(status.HTTP_404_NOT_FOUND, f"Wishlist with id '{wishlist_id}' was not found.")
        return [item.serialize() for item in wishlist.items], status.HTTP_200_OK

    # ------------------------------------------------------------------
    # ADD AN ITEM
    # ------------------------------------------------------------------
    def post(self, wishlist_id):
        """
        Add an Item to a Wishlist

        This endpoint will add an Item, from the product_id and note in the body, to an existing Wishlist
        """
        app.logger.info("Request to create an item in wishlist %s", wishlist_id)
        check_content_type("application/json")
        wishlist = Wishlist.find(wishlist_id)
        if wishlist is None:
            abort(status.HTTP_404_NOT_FOUND, f"Wishlist with id '{wishlist_id}' was not found.")

        item = Item()
        item.deserialize(api.payload)
        item.wishlist_id = wishlist.id
        item.create()
        location = api.url_for(ItemResource, wishlist_id=wishlist_id, item_id=item.id, _external=True)
        return item.serialize(), status.HTTP_201_CREATED, {"Location": location}


######################################################################
#  PATH: /wishlists/{wishlist_id}/items/{item_id}/purchase
######################################################################
@api.route("/wishlists/<int:wishlist_id>/items/<int:item_id>/purchase")
class PurchaseResource(Resource):
    """Purchase action on an Item"""

    # ------------------------------------------------------------------
    # PURCHASE AN ITEM
    # ------------------------------------------------------------------
    def put(self, wishlist_id, item_id):
        """
        Purchase an Item

        This endpoint will mark an Item as purchased within its own Wishlist
        """
        app.logger.info("Request to purchase item %s in wishlist %s", item_id, wishlist_id)
        if Wishlist.find(wishlist_id) is None:
            abort(status.HTTP_404_NOT_FOUND, f"Wishlist with id '{wishlist_id}' was not found.")
        item = Item.find(item_id)
        if item is None or item.wishlist_id != wishlist_id:
            abort(status.HTTP_404_NOT_FOUND, f"Item with id '{item_id}' was not found in this wishlist.")
        item.purchased = True
        item.update()
        return item.serialize(), status.HTTP_200_OK
