1. Client creates/owns their Meta app + WhatsApp number; you collect: app secret, phone_number_id, WABA id, permanent system-user token
2. python manage.py create_business "Name" <phone_number_id> <token> --slug <slug> --waba-id <id> --app-secret <secret> --email <staff email>
   (prints the webhook path and verify token)
3. Fill knowledge_base + bot_persona in /admin
4. Meta app -> WhatsApp -> Configuration: callback URL https://<host>/webhook/<slug>/ , paste the verify token, subscribe to messages
5. Create staff User + StaffProfile
6. Test with scripts/send_test_message.py --slug <slug> (set TEST_APP_SECRET), then a real phone
