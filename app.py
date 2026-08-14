import os

import requests
from dotenv import load_dotenv
from flask import Flask, flash, redirect, render_template, request, url_for

from data_models import db, Author, Book

load_dotenv()

RAPIDAPI_HOST = "chatgpt-42.p.rapidapi.com"
RAPIDAPI_URL = f"https://{RAPIDAPI_HOST}/conversationgpt4-2"

app = Flask(__name__)
app.secret_key = "book-alchemy-dev-secret-key"

basedir = os.path.abspath(os.path.dirname(__file__))
app.config["SQLALCHEMY_DATABASE_URI"] = (
    f"sqlite:///{os.path.join(basedir, 'data/library.sqlite')}"
)

db.init_app(app)

with app.app_context():
    db.create_all()


@app.route("/")
def home():
    sort_by = request.args.get("sort_by", "title")
    query_text = request.args.get("q", "").strip()

    query = Book.query
    if sort_by == "author":
        query = query.join(Author)
    if query_text:
        query = query.filter(Book.title.ilike(f"%{query_text}%"))

    if sort_by == "author":
        books = query.order_by(Author.name).all()
    else:
        books = query.order_by(Book.title).all()

    no_results = bool(query_text) and not books

    return render_template(
        "home.html",
        books=books,
        sort_by=sort_by,
        query_text=query_text,
        no_results=no_results,
    )


@app.route("/add_author", methods=["GET", "POST"])
def add_author():
    if request.method == "POST":
        new_author = Author(
            name=request.form.get("name"),
            birth_date=request.form.get("birthdate"),
            date_of_death=request.form.get("date_of_death"),
        )
        db.session.add(new_author)
        db.session.commit()
        return render_template("add_author.html", message="Author added successfully!")

    return render_template("add_author.html")


@app.route("/add_book", methods=["GET", "POST"])
def add_book():
    authors = Author.query.all()

    if request.method == "POST":
        new_book = Book(
            isbn=request.form.get("isbn"),
            title=request.form.get("title"),
            publication_year=request.form.get("publication_year"),
            author_id=request.form.get("author_id"),
        )
        db.session.add(new_book)
        db.session.commit()
        return render_template(
            "add_book.html", authors=authors, message="Book added successfully!"
        )

    return render_template("add_book.html", authors=authors)


@app.route("/book/<int:book_id>")
def book_detail(book_id):
    book = Book.query.get_or_404(book_id)
    return render_template("book_detail.html", book=book)


@app.route("/author/<int:author_id>")
def author_detail(author_id):
    author = Author.query.get_or_404(author_id)
    return render_template("author_detail.html", author=author)


@app.route("/book/<int:book_id>/delete", methods=["POST"])
def delete_book(book_id):
    book = Book.query.get_or_404(book_id)
    author = book.author

    db.session.delete(book)
    db.session.commit()

    if not author.books:
        db.session.delete(author)
        db.session.commit()

    flash("Book deleted successfully!")
    return redirect(url_for("home"))


@app.route("/author/<int:author_id>/delete", methods=["POST"])
def delete_author(author_id):
    author = Author.query.get_or_404(author_id)

    db.session.delete(author)
    db.session.commit()

    flash("Author and all their books deleted successfully!")
    return redirect(url_for("home"))


@app.route("/book/<int:book_id>/rate", methods=["POST"])
def rate_book(book_id):
    book = Book.query.get_or_404(book_id)
    rating = request.form.get("rating")

    if rating and rating.isdigit() and 1 <= int(rating) <= 10:
        book.rating = int(rating)
        db.session.commit()
        flash("Rating saved!")

    return redirect(url_for("book_detail", book_id=book_id))


@app.route("/recommend")
def recommend():
    api_key = os.environ.get("RAPIDAPI_KEY")
    books = Book.query.all()

    if not api_key:
        return render_template(
            "recommend.html",
            recommendation=None,
            error=(
                "Keine KI-Empfehlung verfügbar: setze die Umgebungsvariable "
                "RAPIDAPI_KEY mit einem eigenen ChatGPT/RapidAPI-Schlüssel "
                "(chatgpt-42 API), um diese Funktion zu aktivieren."
            ),
        )

    if not books:
        return render_template(
            "recommend.html",
            recommendation=None,
            error="Deine Bibliothek ist noch leer, es gibt nichts zu empfehlen.",
        )

    book_lines = [
        f"- {book.title} by {book.author.name}"
        + (f" (rating: {book.rating}/10)" if book.rating else "")
        for book in books
    ]
    prompt = (
        "Here are the books in my personal library:\n"
        + "\n".join(book_lines)
        + "\n\nBased on this list (and the ratings where given), "
        "recommend one book I have not listed that I would likely enjoy, "
        "with a short reason why."
    )

    try:
        response = requests.post(
            RAPIDAPI_URL,
            headers={
                "Content-Type": "application/json",
                "x-rapidapi-host": RAPIDAPI_HOST,
                "x-rapidapi-key": api_key,
            },
            json={
                "messages": [{"role": "user", "content": prompt}],
                "system_prompt": "",
                "temperature": 0.9,
                "top_k": 5,
                "top_p": 0.9,
                "max_tokens": 256,
                "web_access": False,
            },
            timeout=20,
        )
        response.raise_for_status()
        data = response.json()
        recommendation = (
            data.get("result")
            or data.get("message")
            or data.get("response")
            or data.get("text")
            or str(data)
        )
        return render_template("recommend.html", recommendation=recommendation, error=None)
    except requests.RequestException as e:
        return render_template(
            "recommend.html",
            recommendation=None,
            error=f"Anfrage an die KI-API fehlgeschlagen: {e}",
        )


if __name__ == "__main__":
    app.run(debug=True)