from scitex_specsheet.pages._case_fields import unknown_fields


def test_unknown_fields_name_the_place_and_never_echo_values():
    # Arrange
    case = {
        "_note": {"anything": "Should stay private"},
        "titl": "Should stay private",
        "rows": [
            {
                "proof_source": "Should stay private",
                "clips": [{"titel": "Should stay private"}],
                "proof": [{"texts": "Should stay private", "files": [{"pag": 12}]}],
            }
        ],
    }

    # Act
    messages = list(unknown_fields(case))

    # Assert
    assert messages == [
        "case.titl: unknown, ignored. Did you mean title?",
        "case.rows[1].proof_source: unknown, ignored. Did you mean proposal_source?",
        "case.rows[1].clips[1].titel: unknown, ignored. Did you mean title?",
        "case.rows[1].proof[1].texts: unknown, ignored. Did you mean text?",
        "case.rows[1].proof[1].files[1].pag: unknown, ignored. Did you mean page?",
    ]
