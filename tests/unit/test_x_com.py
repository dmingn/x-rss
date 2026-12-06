from app.x_com import parse_user_id, parse_username_from_location


def test_parse_user_id_reads_profile_html() -> None:
    # Arrange
    html = r"\"muting\":false},\"rest_id\":\"118308220\"}}}}"

    # Act
    user_id = parse_user_id(html)

    # Assert
    assert user_id == "118308220"


def test_parse_username_from_location_reads_redirect_path() -> None:
    # Arrange
    location = "/katsukiworks/status/2128056923140620648"

    # Act
    username = parse_username_from_location(location)

    # Assert
    assert username == "katsukiworks"


def test_parse_username_from_location_ignores_web_status_path() -> None:
    # Arrange
    location = "https://x.com/i/status/2128056923140620648"

    # Act
    username = parse_username_from_location(location)

    # Assert
    assert username is None
