def test_task_completion_xp_streak_medal_and_anti_farming(client, create_user_and_token):
    user_id, _, headers = create_user_and_token("gamer@example.com", "gamer1")

    create_res = client.post(
        "/api/v1/tareas/",
        json={
            "usuario_id": user_id,
            "titulo": "Completar rutina de lectura",
            "descripcion": "Leer 20 páginas",
            "estado": "pendiente",
            "xp_recompensa": 50,
        },
        headers=headers,
    )
    assert create_res.status_code == 201
    tarea_id = create_res.json()["id"]

    complete_res = client.put(
        f"/api/v1/tareas/{tarea_id}",
        json={"estado": "completada"},
        headers=headers,
    )
    assert complete_res.status_code == 200
    assert complete_res.json()["xp_otorgada"] is True

    # Toggle back to pendiente and complete again -> anti-farming prevents duplicate XP
    client.put(f"/api/v1/tareas/{tarea_id}", json={"estado": "pendiente"}, headers=headers)
    client.put(f"/api/v1/tareas/{tarea_id}", json={"estado": "completada"}, headers=headers)

    profile = client.get(f"/api/v1/usuarios/{user_id}", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["xp_total"] == 50
    assert profile.json()["racha_actual"] == 1

    history = client.get(f"/api/v1/historial-xp/usuario/{user_id}", headers=headers)
    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["cantidad_xp"] == 50

    medals = client.get(f"/api/v1/medallas/usuario/{user_id}", headers=headers)
    assert medals.status_code == 200
    assert len(medals.json()) == 1


def test_leaderboard_ordering_and_idor_on_tasks_routines(client, api_headers, create_user_and_token):
    u1_id, _, h1 = create_user_and_token("u1@example.com", "leader1")
    u2_id, _, h2 = create_user_and_token("u2@example.com", "leader2")

    t1 = client.post(
        "/api/v1/tareas/",
        json={"usuario_id": u1_id, "titulo": "Tarea Grande", "xp_recompensa": 120},
        headers=h1,
    )
    assert t1.status_code == 201
    t1_id = t1.json()["id"]
    client.put(f"/api/v1/tareas/{t1_id}", json={"estado": "completada"}, headers=h1)

    t2 = client.post(
        "/api/v1/tareas/",
        json={"usuario_id": u2_id, "titulo": "Tarea Pequeña", "xp_recompensa": 20},
        headers=h2,
    )
    assert t2.status_code == 201
    t2_id = t2.json()["id"]
    client.put(f"/api/v1/tareas/{t2_id}", json={"estado": "completada"}, headers=h2)

    # Leaderboard ordered descending by XP (and u1 leveled up to Aprendiz >= 100 XP)
    lb = client.get("/api/v1/usuarios/leaderboard", headers=api_headers)
    assert lb.status_code == 200
    assert [u["nombre_usuario"] for u in lb.json()[:2]] == ["leader1", "leader2"]
    assert lb.json()[0]["nivel_actual"]["numero_nivel"] == 2

    # IDOR protections on tasks and routines
    assert client.get(f"/api/v1/tareas/{t1_id}", headers=h2).status_code == 403
    assert client.get(f"/api/v1/tareas/usuario/{u1_id}", headers=h2).status_code == 403

    r1 = client.post(
        "/api/v1/rutinas/",
        json={"usuario_id": u1_id, "nombre": "Rutina Privada"},
        headers=h1,
    )
    assert r1.status_code == 201
    assert client.get(f"/api/v1/rutinas/{r1.json()['id']}", headers=h2).status_code == 403


def test_friend_request_mobile_accept_and_idor(client, create_user_and_token):
    u1_id, _, h1 = create_user_and_token("f1@example.com", "friend1")
    u2_id, _, h2 = create_user_and_token("f2@example.com", "friend2")

    req = client.post(
        "/api/v1/amistades/solicitudes",
        json={"usuario_id_1": u1_id, "usuario_id_2": u2_id},
        headers=h1,
    )
    assert req.status_code == 201
    amistad_id = req.json()["id"]

    # Sender cannot accept their own sent request
    sender_accept = client.put(f"/api/v1/amistades/solicitudes/{amistad_id}/aceptar", headers=h1)
    assert sender_accept.status_code == 403

    # Recipient accepts via mobile route
    accept = client.put(f"/api/v1/amistades/solicitudes/{amistad_id}/aceptar", headers=h2)
    assert accept.status_code == 200
    assert accept.json()["estado"] == "aceptada"
