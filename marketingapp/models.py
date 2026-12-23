
from django.db import models
from configapp.models import *
from django.conf import settings
from django.db import models
from django.utils import timezone
from datetime import  timedelta,datetime,date
import datetime
class UserQualifiedLeads(models.Model):
    LeadId = models.CharField(unique=True, max_length=20)
    Salutation = models.CharField(max_length=20,blank=True,null=True)
    LeadFirstName = models.CharField(max_length=50,blank=True, null=True)
    File= models.FileField(blank=True,null=True)
    FileName =models.CharField(max_length=250,blank=True,null=True)
    LeadLastName = models.CharField(max_length=50, blank=True, null=True)
    leadchoice = [('From Contact', 'From Contact'), ('From Enquiry', 'From Enquiry'), ('From Web', 'From Web'),
                  ('From SocialMedia', 'From SocialMedia'),('From Campaign','From Campaign')]
    LeadType = models.CharField(max_length=100,blank=True, null=True)
    Pincode=models.CharField(max_length=250,blank=True,null=True)
    CompanyName = models.CharField(max_length=100,blank=True, null=True)
    PhoneNo = models.CharField(max_length=20,blank=True, null=True,unique=True)
    EmailId = models.CharField(max_length=100, unique=True,blank=True, null=True)
    WebsiteURL = models.CharField(max_length=10000,blank=True,null=True)
    BuildingDoorNo =models.CharField(max_length=10000,blank=True,null=True)
    StreetName = models.CharField(max_length=50,blank=True, null=True)
    AreaName = models.CharField(max_length=50,blank=True, null=True)
    City = models.CharField(max_length=50,blank=True, null=True)
    State = models.CharField(max_length=50,blank=True, null=True)
    Country = models.CharField(max_length=50,blank=True, null=True)
    LeadSource = models.CharField(max_length=1000,blank=True, null=True)
    LeadScore = models.IntegerField(default=0,blank=True,null=True)
    StatusChoice = [('Cool', 'Cool'), ('Warm', 'Warm'), ('Hot', 'Hot')]
    Lead_Stage = models.CharField(max_length=250, null=True, blank=True, choices=StatusChoice)
    Recommaned_Action=models.CharField(max_length=1000,null=True, blank=True)
    Lead_Status=models.CharField(max_length=100, default="open",blank=True, null=True )
    LifeCycleStage=models.CharField(max_length=250,null=True,blank=True)
    Maps = models.CharField(max_length=10000, default='',blank=True,null=True)
    LeadDescription = models.CharField(max_length=2500,null=True,blank=True)
    LeadMLQStatus = models.BooleanField(default=False)
    LeadMLQuestions = models.JSONField(null=True,blank=True)
    LeadSLQStatus = models.BooleanField(default=False)
    LeadSLQuestions = models.JSONField(null=True,blank=True)
    LeadQualifyStatus = models.BooleanField(default=False)
    GrowthChoice = [('Up', 'Up'), ("Down", "Down")]
    Lead_Owner=models.CharField(max_length=100,blank=True,null=True)
    Lead_Owner_Id=models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,related_name="leadownerqualified", blank=True,null=True)
    Job_Title = models.CharField(max_length=1000,blank=True,null=True)
    Job_Role = models.CharField(max_length=1000,blank=True,null=True)
    Designation = models.CharField(max_length=1000,blank=True,null=True)
    Decissionmaker = models.BooleanField(default=False)
    Yrs_of_Experience= models.CharField(max_length=1000,blank=True,null=True)
    LeadNoOfEmployees = models.IntegerField(blank=True,null=True)
    Lead_Industry = models.CharField(max_length=100,blank=True,null=True)
    LeadCompanyTurnOver = models.FloatField(blank=True,null=True)
    Head_Quarter=models.CharField(max_length=1000,blank=True,null=True)
    LeadLocation=models.CharField(max_length=1000,null=True,blank=True)
    Year_of_Founded=models.CharField(max_length=1000,blank=True,null=True)
    Organization_structure = models.CharField(max_length=1000,blank=True,null=True)
    LeadSource = models.CharField(max_length=100,blank=True,null=True)
    Budget_Availability = models.CharField(max_length=1000,blank=True,null=True)
    Budget= models.CharField(max_length=1000,blank=True,null=True)
    Level_of_detail_provided = models.CharField(max_length=1000,blank=True,null=True)
    Previous_purchases =models.CharField(max_length=1000,blank=True,null=True)
    Campaign_Id=models.CharField(max_length=100,blank=True,null=True)
    ContactId=models.CharField(max_length=100,blank=True,null=True)
    Callconnected=models.BooleanField(default=False)
    MobileCountry_Id=models.CharField(max_length=100,blank=True,null=True)
    Deal_Created = models.BooleanField(default=False)
    LeadGrowth = models.CharField(max_length=250, choices=GrowthChoice, default="Down",blank=True,null=True)
    prediction = models.CharField(max_length=250, blank=True, null=True)
    Is_Deleted = models.BooleanField(default=False)
    Lead_Json = models.JSONField(default=dict,blank=True,null=True)
    Company_status = models.BooleanField(default=False)
    MQL_Qualified_Date = models.DateField(default=datetime.date.today, blank=True)
    SQL_Qualified_Date = models.DateField(default=datetime.date.today, blank=True)
    Created_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,blank=True,null=True)
    Created_Date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    Updated_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='Userupdatedqualifiedlead',blank=True,null=True)
    Updated_Date = models.DateTimeField(db_column='UPDATED_DATE', null=True, blank=True)
    Ratings = models.CharField(max_length=250,blank=True,null=True)
    Tags = models.JSONField(default=list,null=True,blank=True)
    Source_Details = models.CharField(max_length=250,blank=True,null=True)
    Notes = models.CharField(max_length=250,blank=True,null=True)
    Prefered_Contact_Method = models.CharField(max_length=250,blank=True,null=True)
    Fax = models.CharField(max_length=250,blank=True,null=True)
    LinkedIn_Profile = models.CharField(max_length=250,blank=True,null=True)
    Twitter_Profile = models.CharField(max_length=250,blank=True,null=True)
    Date_Of_Birth = models.CharField(max_length=250,blank=True,null=True)
    Mobile_No = models.CharField(max_length=20,blank=True, null=True,unique=True)
    class Meta:
        db_table = 'UserQualifiedLeads'

class UserLeadNotes(models.Model):
    LeadNotes_Id=models.CharField(unique=True, max_length=20)
    Subject=models.CharField(max_length=1000,blank=True)
    Lead_Id=models.ForeignKey(UserQualifiedLeads,on_delete=models.CASCADE,blank=True,null=True)
    Notes=models.CharField(max_length=10000)
    Active_Flag=models.BooleanField(default=False)
    Is_Deleted = models.BooleanField(default=False)
    Created_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,related_name="CreatedUserLeadNotes")
    Created_Date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    Updated_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,related_name="updateUserLeadNotes")
    Updated_Date = models.DateTimeField(db_column='UPDATED_DATE', null=True, blank=True)

    class Meta:
        db_table ='UserLeadNotes'

class UserLeadMailMaster(models.Model):

    MailId = models.CharField(max_length=25, unique=True)
    # MailConfiguration = models.ForeignKey(UserMailConfiguration, on_delete=models.CASCADE)
    MailSubject = models.CharField(max_length=25000)
    MailBody = models.TextField()
    file=models.CharField(max_length=2500000,null=True)
    Lead_Id=models.ForeignKey(UserQualifiedLeads, on_delete=models.CASCADE,blank=True,null=True)
    RecevierMailId = models.CharField(max_length=250)
    NoofTimesMailOpened = models.IntegerField(default=0)
    NoofTimesMailClicked = models.IntegerField(default=0)
    NoofTimesFileisDownloaded = models.IntegerField(default=0)
    RecevierResponded = models.BooleanField(default=False)
    MailBouned = models.BooleanField(default=False)
    MailReplied = models.BooleanField(default=False)
    MailSentDate = models.DateField(default=datetime.date.today)
    Created_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='UserLeadMailCreatedBy')
    Created_Date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    Updated_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='UserLeadMailUpdatedBy')
    Updated_Date = models.DateTimeField(db_column='UPDATED_DATE', null=True, blank=True)

    class Meta:
        db_table = 'UserLeadMailMaster'


class Deal(models.Model):
    Deal_Id=models.CharField(unique=True, max_length=20)
    Deal_Code=models.CharField(max_length=100,blank=True)
    Deal_Name=models.CharField(max_length=100,blank=True,null=True)
    Deal_Type=models.CharField(max_length=100,blank=True,null=True)
    Account_Name=models.CharField(max_length=100,blank=True,null=True)
    Lead_Id=models.ForeignKey(UserQualifiedLeads, on_delete=models.CASCADE,blank=True,null=True)
    Lead_Name=models.CharField(max_length=100,blank=True,null=True)
    Contact_Person=models.CharField(max_length=100,blank=True,null=True)
    Phoene=models.CharField(max_length=100,blank=True,null=True)
    Amount=models.IntegerField(default=0,blank=True,null=True)
    Deal_Owner=models.CharField(max_length=100,blank=True,null=True)
    DealScore=models.FloatField(default=0,blank=True,null=True)
    ApproxDealAmount = models.FloatField(default=0,blank=True,null=True)
    ActualDealAmount = models.FloatField(default=0,blank=True,null=True)
    MinimumTurnOver=models.FloatField(default=0,blank=True,null=True)
    Current_Status=models.CharField(max_length=100,blank=True,null=True)
    Deal_Stage=models.CharField(max_length=255,blank=True,null=True)
    Lost_Reason=models.CharField(max_length=255,blank=True,null=True)
    Lead_Source=models.CharField(max_length=255,blank=True,null=True)
    Deal_Competitor=models.JSONField(default=dict,blank=True,null=True)
    Deal_Probablity=models.CharField(max_length=1000,blank=True,null=True)
    Probability_Id=models.IntegerField(default=0,blank=True,null=True)
    Next_Step=models.CharField(max_length=1000,blank=True,null=True)
    Deal_Note=models.TextField(max_length=10000,blank=True,null=True)
    ExpClosing_Date=models.DateTimeField(default=timezone.now)
    Recommaned_Action=models.CharField(max_length=100,blank=True,null=True)
    Prediction=models.CharField(max_length=100,blank=True,null=True)
    Active_Flag=models.BooleanField(default=False)
    Is_Deleted = models.BooleanField(default=False)
    Deal_Json = models.JSONField(default=dict,blank=True,null=True)
    Won_Deal_Date=models.DateField(default=datetime.date.today,blank=True,null=True)
    Created_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,blank=True,null=True)
    Created_Date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    Updated_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,related_name="updateDeal",blank=True,null=True)
    Updated_Date = models.DateTimeField(db_column='UPDATED_DATE', null=True, blank=True)
    Pipeline_Name = models.CharField(max_length=100, blank=True, null=True)
    Contact_Id=models.ForeignKey(TblMasterCompanycontacts,on_delete=models.CASCADE,blank=True,null=True)
    # UserLeadfromCampaign_Id = models.ForeignKey(UserCampaign, on_delete=models.CASCADE,blank=True,null=True)
    # SocialMediaCampaign_Id=models.ForeignKey(SocialMediaPromotion,on_delete=models.CASCADE,blank=True,null=True)
    Campaign_Name = models.CharField(max_length=100,blank=True,null=True)
    Attachfile = models.FileField(max_length=100,blank=True,null=True)


    class Meta:

        db_table ='Deal'


class DealActivities(models.Model):
    DealActivities_Id=models.CharField(unique=True,max_length=20)
    Deal_Id=models.ForeignKey(Deal,on_delete=models.CASCADE)
    Task=models.CharField(max_length=10000)
    Task_Description=models.CharField(max_length=10000)
    Expected_Date=models.default=datetime.date.today
    Expected_Time=models.TimeField()
    Activity_Type=models.CharField(max_length=100)
    Active_Flag=models.BooleanField(default=False)
    Is_Deleted = models.BooleanField(default=False)
    Default_Date = models.DateTimeField(default=timezone.now)
    # Reminder_Id=models.ForeignKey(UserRemainder, on_delete=models.CASCADE,blank=True,null=True)
    Created_By = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name="DealActivitiesActivities")
    Created_Date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    Updated_By = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name="DealActivitiesupdatedActivities")
    Updated_Date = models.DateTimeField(db_column='UPDATED_DATE', null=True, blank=True)
    class Meta:
        db_table ='DealActivities'

class DealNotes(models.Model):
    Subject=models.CharField(max_length=1000,blank=True)
    DealNotes_Id=models.CharField(unique=True,max_length=20)
    Deal_Id=models.ForeignKey(Deal,on_delete=models.CASCADE)
    Active_Flag=models.BooleanField(default=False)
    Notes=models.CharField(max_length=100000)
    Is_Deleted = models.BooleanField(default=False)
    Created_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    Created_Date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    Updated_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,related_name="updateDealNotes")
    Updated_Date = models.DateTimeField(db_column='UPDATED_DATE', null=True, blank=True)
    class Meta:
        db_table ='DealNotes'



class UserContactList(models.Model):
    ContactListId = models.CharField(unique=True, max_length=20)
    ListName = models.CharField(max_length=1000)
    TotalLeads = models.IntegerField()
    Location=models.CharField(max_length=1000)
    ListIndustry = models.CharField(max_length=100,blank=True,null=True)
    Is_Deleted = models.BooleanField(default=False)
    Vennilacontact=models.ManyToManyField(UserQualifiedLeads,blank=True)
    Created_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,blank=True,null=True)
    Created_Date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    Updated_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='UserupdatedContactlist',blank=True,null=True)
    Updated_Date = models.DateTimeField(db_column='UPDATED_DATE', null=True, blank=True)

    class Meta:
        db_table = 'UserContactList'

class UserCallCenterList(models.Model):
    AccountContact = models.ManyToManyField(TblMasterCompanydetails,blank=True)
    ContactListId = models.CharField(unique=True, max_length=20,blank=True,null=True)
    ListName = models.CharField(max_length=1000,blank=True,null=True)
    TotalLeads = models.IntegerField()
    Call_Date = models.DateField(default=datetime.date.today, blank=True)
    SQL_Qualified_Date = models.DateField(default=datetime.date.today, blank=True)
    Description=models.CharField(max_length=1000,blank=True,null=True)
    Location=models.JSONField(default=list,null=True,blank=True)
    Course=models.JSONField(default=dict,blank=True,null=True)
    ListIndustry = models.JSONField(default=list,null=True,blank=True)
    Is_Deleted = models.BooleanField(default=False)
    Vennilacontact=models.ManyToManyField(UserQualifiedLeads,blank=True)
    Created_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    Created_Date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    Updated_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='UserupdatedUserCallCenterList')
    Updated_Date = models.DateTimeField(db_column='UPDATED_DATE', null=True, blank=True)

    class Meta:
        db_table = 'UserCallCenterList'


class KnowlarityConfiguration(models.Model):

    API_Key=models.CharField(max_length=250,blank=True,null=True)
    Content_Type=models.CharField(max_length=250,blank=True,null=True)
    Header_Key=models.CharField(max_length=250,blank=True,null=True)
    User_Id = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    Knowlarity_Number=models.CharField(max_length=250,blank=True,null=True)
    Knowlarity_CallerId=models.CharField(max_length=250,blank=True,null=True)
    Created_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='UserKnowlarityConfiguration')
    Created_Date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    Updated_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='UserUpdateKnowlarityConfiguration')
    Updated_Date = models.DateTimeField(db_column='UPDATED_DATE', null=True, blank=True)


    class Meta:
        db_table = 'KnowlarityConfiguration'
    

class UserRemainder(models.Model):
    RemainderDueDate=models.CharField(max_length=10000,blank=True)
    Remainder_Id=models.CharField(unique=True,max_length=100)
    Repeat_EveryDay=models.CharField(max_length=10000,blank=True)
    DueDate=models.DateField(default=datetime.date.today, blank=True)
    ReminderFor=models.CharField(max_length=10000,blank=True)
    RemainderMessage=models.CharField(max_length=10000,blank=True)
    Status = models.CharField(max_length=1000, blank=True, null=True)
    Is_Deleted=models.BooleanField(default=False)
    Created_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='CreatedUserRemainder')
    Created_Date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    Updated_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='UpdatedUserRemainder')
    Updated_Date = models.DateTimeField(db_column='UPDATED_DATE', null=True, blank=True)
    class Meta:
        db_table = 'UserRemainder'

class UserQualifiedLeadsActivities(models.Model):
    UserQualifiedLeadsActivities_Id=models.CharField(unique=True,max_length=20)
    Lead_Id=models.ForeignKey(UserQualifiedLeads,on_delete=models.CASCADE,blank=True,null=True)
    Task=models.CharField(max_length=10000)
    Task_Description=models.CharField(max_length=10000)
    Expected_Date = models.DateField(default=datetime.date.today, blank=True, null=True)

    Reminder_Id=models.ForeignKey(UserRemainder, on_delete=models.CASCADE,blank=True,null=True)
    Expected_Time=models.TimeField()
    Activity_Type=models.CharField(max_length=100)
    Active_Flag=models.BooleanField(default=False)
    Is_Deleted = models.BooleanField(default=False)
    Default_Date = models.DateTimeField(default=timezone.now)
    Created_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='UserQualifiedLeadsActivities')
    Created_Date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    Updated_By = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='updateUserQualifiedLeadsActivities')
    Updated_Date = models.DateTimeField(db_column='UPDATED_DATE', null=True, blank=True)
    class Meta:
        db_table ='UserQualifiedLeadsActivities'

class AccountNote(models.Model):
    """Persistent free-text note attached to a customer / supplier account (company master)."""
    ROLE_CHOICES = [('customer', 'Customer'), ('supplier', 'Supplier')]
    account = models.ForeignKey('configapp.TblMasterCompanydetails', on_delete=models.CASCADE, related_name='account_notes')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='customer')
    content = models.TextField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(default=timezone.now)
    deleted = models.BooleanField(default=False)

    class Meta:
        db_table = 'AccountNote'
        ordering = ['-created_date', '-id']


# Alias matching CustomerAccountNote naming convention (same underlying table)
CustomerAccountNote = AccountNote
